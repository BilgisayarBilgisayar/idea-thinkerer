"""A sample extra tool for the tests of the tools rule. No tools are installed in Ubuntu now
(rules.TOOLS is empty; MATLAB was tried, phase0/FINDINGS.md test 9), so a test module that needs one
imports setUpModule and tearDownModule from here, and the sample is there while its tests run."""
import rules

SAMPLE = {"matlab": {"label": "MATLAB", "sites": ["mathworks.com", "*.mathworks.com"],
                     "about": "MATLAB for Linux inside Ubuntu, under your license",
                     "use": "MATLAB for Linux, run as `matlab -batch \"<code>\"`."}}


def setUpModule():
    rules.TOOLS.update(SAMPLE)


def tearDownModule():
    for key in SAMPLE:
        rules.TOOLS.pop(key, None)
