from fastapi import APIRouter

from app.verifier.environment_detector import detect_toolchain

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/toolchain")
def get_toolchain() -> dict:
    return detect_toolchain().model_dump(mode="json")
