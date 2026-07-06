import ctypes
from ctypes import wintypes

# Structures for SetWindowCompositionAttribute
class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_int),
        ("AnimationId", ctypes.c_int)
    ]

class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t)
    ]

# Constants
ACCENT_DISABLED = 0
ACCENT_ENABLE_GRADIENT = 1
ACCENT_ENABLE_TRANSPARENTGRADIENT = 2
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4 # Windows 10 1803+
ACCENT_INVALID_STATE = 5

WCA_ACCENT_POLICY = 19

def set_acrylic_effect(hwnd, enable=True, gradient_color="ffffff", opacity=100, blur=False):
    user32 = ctypes.windll.user32
    set_window_composition_attribute = user32.SetWindowCompositionAttribute
    set_window_composition_attribute.argtypes = (ctypes.c_void_p, ctypes.POINTER(WINDOWCOMPOSITIONATTRIBDATA))
    set_window_composition_attribute.restype = ctypes.c_int

    if enable:
        # Color: AABBGGRR
        r = int(gradient_color[0:2], 16)
        g = int(gradient_color[2:4], 16)
        b = int(gradient_color[4:6], 16)
        a = int(opacity)
        
        # Correct format 0xAABBGGRR
        color = (a << 24) | (b << 16) | (g << 8) | r
        
        policy = ACCENT_POLICY()
        # blur=True 使用磨砂效果，blur=False 使用纯透明
        policy.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND if blur else ACCENT_ENABLE_TRANSPARENTGRADIENT
        policy.AccentFlags = 2
        policy.GradientColor = color
        policy.AnimationId = 0
        
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(policy)
        data.SizeOfData = ctypes.sizeof(policy)
        
        set_window_composition_attribute(int(hwnd), ctypes.byref(data))
    else:
        policy = ACCENT_POLICY()
        policy.AccentState = ACCENT_DISABLED
        policy.AccentFlags = 0
        policy.GradientColor = 0
        policy.AnimationId = 0
        
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(policy)
        data.SizeOfData = ctypes.sizeof(policy)
        
        set_window_composition_attribute(int(hwnd), ctypes.byref(data))

