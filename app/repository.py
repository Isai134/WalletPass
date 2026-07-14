from __future__ import annotations

from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr

from .config import get_settings
from .models import InvitationStatus, utc_now_iso


class InvitationRepository:
    def __init__(self) -> None:
        settings = get_settings()
        self._table = boto3.resource("dynamodb", region_name=settings.aws_region).Table(settings.table_name)

    def create(self, item: dict[str, Any]) -> dict[str, Any]:
        self._table.put_item(Item=item, ConditionExpression="attribute_not_exists(id)")
        return item

    def get(self, invitation_id: str) -> dict[str, Any] | None:
        response = self._table.get_item(Key={"id": invitation_id}, ConsistentRead=True)
        return response.get("Item")

    def delete(self, item_id: str) -> None:
        self._table.delete_item(Key={"id": item_id})

    def list_by_tenant(self, tenant_id: str, kind: str = "b2b_pass") -> list[dict[str, Any]]:
        # MVP: filtered scan. The table is keyed by id only; a tenant_id GSI is
        # the planned upgrade once pass volume makes scans expensive (see infra TODO).
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {"FilterExpression": Attr("tenant_id").eq(tenant_id) & Attr("kind").eq(kind)}
        while True:
            response = self._table.scan(**kwargs)
            items.extend(response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                return items
            kwargs["ExclusiveStartKey"] = last_key

    def set_pass_key(self, invitation_id: str, pass_s3_key: str) -> None:
        self._table.update_item(
            Key={"id": invitation_id},
            UpdateExpression="SET pass_s3_key = :key, updated_at = :now",
            ExpressionAttributeValues={":key": pass_s3_key, ":now": utc_now_iso()},
        )

    def update_fields(self, invitation_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        if not updates:
            return self.get(invitation_id)
        now = utc_now_iso()
        expression_names = {"#updated_at": "updated_at"}
        expression_values: dict[str, Any] = {":updated_at": now}
        assignments = ["#updated_at = :updated_at"]
        for index, (field, value) in enumerate(updates.items()):
            name_key = f"#field{index}"
            value_key = f":value{index}"
            expression_names[name_key] = field
            expression_values[value_key] = value
            assignments.append(f"{name_key} = {value_key}")
        try:
            response = self._table.update_item(
                Key={"id": invitation_id},
                ConditionExpression=Attr("id").exists(),
                UpdateExpression="SET " + ", ".join(assignments),
                ExpressionAttributeNames=expression_names,
                ExpressionAttributeValues=expression_values,
                ReturnValues="ALL_NEW",
            )
            return response.get("Attributes")
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            return None

    def update_fields_if_version(
        self,
        item_id: str,
        updates: dict[str, Any],
        expected_version: int,
    ) -> dict[str, Any] | None:
        """Atomically apply an optimistic-lock update.

        Brand editing can be open in multiple tabs and asset uploads take long
        enough for races to be realistic. The generic update method remains
        unchanged for legacy entities; versioned records use this conditional
        DynamoDB write.
        """
        if not updates:
            return self.get(item_id)
        expression_names: dict[str, str] = {}
        expression_values: dict[str, Any] = {":expected_version": expected_version}
        assignments: list[str] = []
        for index, (field, value) in enumerate(updates.items()):
            name_key = f"#field{index}"
            value_key = f":value{index}"
            expression_names[name_key] = field
            expression_values[value_key] = value
            assignments.append(f"{name_key} = {value_key}")
        try:
            response = self._table.update_item(
                Key={"id": item_id},
                ConditionExpression=Attr("id").exists() & Attr("version").eq(expected_version),
                UpdateExpression="SET " + ", ".join(assignments),
                ExpressionAttributeNames=expression_names,
                ExpressionAttributeValues=expression_values,
                ReturnValues="ALL_NEW",
            )
            return response.get("Attributes")
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            return None

    def respond(self, invitation_id: str, status: InvitationStatus) -> dict[str, Any] | None:
        now = utc_now_iso()
        timestamp_field = "accepted_at" if status == InvitationStatus.accepted else "declined_at"
        try:
            response = self._table.update_item(
                Key={"id": invitation_id},
                # legacy invitations only: memory/datepass/b2b/tenant items all carry a kind
                ConditionExpression=Attr("id").exists() & Attr("kind").not_exists(),
                UpdateExpression=f"SET #status = :status, updated_at = :now, {timestamp_field} = :now",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":status": status.value, ":now": now},
                ReturnValues="ALL_NEW",
            )
            return response.get("Attributes")
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            return None
