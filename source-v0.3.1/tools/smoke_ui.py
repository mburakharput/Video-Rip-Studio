from pathlib import Path
from video_rip_studio.diagnostics import self_test
import sys
sys.exit(self_test(Path(__file__).resolve().parent.parent/'delivery'/'test-artifacts'))
