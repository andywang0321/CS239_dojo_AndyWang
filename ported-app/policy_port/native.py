"""Select the installed native interpreter in a minimal offline container.

Souffle is installed in the image at /opt/souffle/usr/bin together with the mcpp
preprocessor it requires, so no launcher script is materialised. The check sandbox
mounts /tmp with noexec, so an executable temporary launcher could never be selected
there. Selection therefore happens on PATH, not by writing an executable file.
"""
import os
from shutil import which


INSTALLED = '/opt/souffle/usr/bin'
SOUFFLE = INSTALLED + '/souffle'


def configuration():
    """Non-secret launch diagnostics, not evidence about a host worker's PATH."""
    return {'selectedExecutable': which('souffle'),
            'installedExecutable': SOUFFLE,
            'preprocessor': which('mcpp'),
            'scope': 'application process only; external worker environment unknown'}


def configure_native():
    """Put the installed native interpreter first on PATH for framework calls."""
    path = os.environ.get('PATH', os.defpath)
    if path.split(os.pathsep)[0] != INSTALLED:
        os.environ['PATH'] = INSTALLED + os.pathsep + path
