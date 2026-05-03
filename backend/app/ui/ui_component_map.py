from app.schemas.app_ir import ScreenType, UIComponent, UIComponentType


def components_for_screen_type(screen_type: ScreenType) -> list[UIComponent]:
    if screen_type == ScreenType.login:
        return [
            UIComponent(type=UIComponentType.textfield, label="Email", confidence=0.45),
            UIComponent(type=UIComponentType.textfield, label="Password", confidence=0.45),
            UIComponent(type=UIComponentType.button, label="Sign in", confidence=0.45),
        ]
    if screen_type in {ScreenType.list, ScreenType.dashboard}:
        return [
            UIComponent(type=UIComponentType.navbar, confidence=0.35),
            UIComponent(type=UIComponentType.list, confidence=0.42),
        ]
    if screen_type == ScreenType.form:
        return [
            UIComponent(type=UIComponentType.form, confidence=0.42),
            UIComponent(type=UIComponentType.button, label="Submit", confidence=0.38),
        ]
    return [UIComponent(type=UIComponentType.unknown, confidence=0.2)]

