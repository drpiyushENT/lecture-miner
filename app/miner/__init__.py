import os
os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"  # Intel's speech library reports usage counts to Google Analytics unless told not to
import sys
if sys.platform == "darwin" and os.path.exists("/etc/ssl/cert.pem"): os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")  # Python's own copy on a Mac has no list of trusted sites
VERSION = "1.0"
