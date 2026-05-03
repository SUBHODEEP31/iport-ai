from app.schemas.app_ir import AppIR, DetectedSourceType, Screen, ScreenType, UIComponent, UIComponentType


def test_app_ir_schema_validation() -> None:
    app_ir = AppIR(
        app_name="Sample",
        detected_source_type=DetectedSourceType.android,
        screens=[
            Screen(
                name="LoginScreen",
                type=ScreenType.login,
                ui_components=[UIComponent(type=UIComponentType.button, label="Sign in", confidence=0.8)],
            )
        ],
    )

    assert app_ir.screens[0].ui_components[0].confidence == 0.8
    assert app_ir.detected_source_type == DetectedSourceType.android

