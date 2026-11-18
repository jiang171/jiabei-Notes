"""通用 UI 动效辅助工具（平滑淡入淡出、高度收折、属性过渡）。"""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget


def fade_in_widget(widget: QWidget, duration_ms: int = 180) -> QPropertyAnimation:
    """为控件添加轻量平滑淡入动效，动画完成后自动移除 GraphicsEffect 避免嵌套渲染开销。"""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def _cleanup():
        if widget is not None and widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)

    anim.finished.connect(_cleanup)
    widget._fade_anim = anim
    anim.start()
    return anim


def fade_out_and_call(widget: QWidget, callback, duration_ms: int = 200) -> QPropertyAnimation:
    """平滑淡出控件并在结束时执行回调（如任务完成退场）。"""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(1.0)
    widget.setGraphicsEffect(effect)

    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(1.0)
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.InCubic)
    anim.finished.connect(callback)
    widget._fade_anim = anim
    anim.start()
    return anim
