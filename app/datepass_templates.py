from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DatePassTemplate:
    id: str
    name: str
    mood: str
    accent: str
    background: str
    foreground: str
    label: str
    origin: str
    destination: str


TEMPLATES: tuple[DatePassTemplate, ...] = (
    DatePassTemplate(
        id="first-date",
        name="First Date",
        mood="Clean, soft and a little cinematic",
        accent="#ffb4a2",
        background="rgb(24, 27, 35)",
        foreground="rgb(255, 255, 255)",
        label="rgb(255, 202, 190)",
        origin="Today",
        destination="Us",
    ),
    DatePassTemplate(
        id="coffee",
        name="Coffee Run",
        mood="Warm, casual and easy to say yes to",
        accent="#f6c177",
        background="rgb(29, 28, 32)",
        foreground="rgb(255, 250, 241)",
        label="rgb(246, 193, 119)",
        origin="Busy Day",
        destination="Coffee",
    ),
    DatePassTemplate(
        id="dinner",
        name="Dinner Night",
        mood="Elegant, direct and a tiny bit dramatic",
        accent="#9ccfd8",
        background="rgb(18, 23, 31)",
        foreground="rgb(245, 248, 255)",
        label="rgb(156, 207, 216)",
        origin="Plans",
        destination="Dinner",
    ),
)


def get_template(template_id: str | None) -> DatePassTemplate:
    normalized = (template_id or "").strip()
    for template in TEMPLATES:
        if template.id == normalized:
            return template
    return TEMPLATES[0]


def template_options() -> list[dict[str, str]]:
    return [
        {
            "id": template.id,
            "name": template.name,
            "mood": template.mood,
            "accent": template.accent,
        }
        for template in TEMPLATES
    ]
