@echo off
rem The map of v2 itself: how far each part is (checks\v2_map.py). Closes by itself after 3 hours without a page view.
start "" pythonw "%~dp0checks\v2_map.py"
