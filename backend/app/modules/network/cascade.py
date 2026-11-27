"""Direction rules for the live fibre distribution cascade."""

from fastapi import HTTPException

CASCADE = ("OLT", "ODF", "CABINET", "FDT", "FAT", "ONU")
NEXT_STAGE = dict(zip(CASCADE[:-1], CASCADE[1:], strict=True))


def cascade_error(source_type: str | None, dest_type: str | None) -> str | None:
    # Auxiliary devices and cabinet-to-cabinet spans have their own workflows.
    if source_type not in CASCADE or dest_type not in CASCADE:
        return None
    if NEXT_STAGE.get(source_type) == dest_type or source_type == dest_type == "CABINET":
        return None
    return f"{source_type} cannot feed {dest_type} directly. Follow the cascade: {' → '.join(CASCADE)}."


def validate_cascade(source_type: str | None, dest_type: str | None) -> None:
    if problem := cascade_error(source_type, dest_type):
        raise HTTPException(422, problem)
