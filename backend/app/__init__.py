import os
import sys

if sys.platform == "win32":
    # PyMuPDF and onnxruntime need the Microsoft C++ runtime. msvc-runtime installs it here.
    _dll_dir = os.path.join(sys.prefix, "Scripts")
    if os.path.isdir(_dll_dir):
        os.add_dll_directory(_dll_dir)
