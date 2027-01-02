"""Constants for Matter Camera PTZ & Privacy."""
from __future__ import annotations

DOMAIN = "matter_camera_ptz"

CONF_NODE_ID = "node_id"
CONF_ENDPOINT_ID = "endpoint_id"
CONF_CAMERA_NAME = "name"

# Matter 1.5 Camera Cluster IDs
CLUSTER_BASIC_INFORMATION = 40          # 0x0028
CLUSTER_AV_STREAM_MANAGEMENT = 1361     # 0x0551
CLUSTER_AV_SETTINGS_USER_LEVEL = 1362   # 0x0552

# CameraAvStreamManagement (0x0551) attributes
ATTR_SOFT_RECORDING_PRIVACY = 19
ATTR_SOFT_LIVESTREAM_PRIVACY = 20
ATTR_HARD_PRIVACY = 21
ATTR_FEATURE_MAP = 65532

# CameraAvStreamManagement FeatureMap bits
FEATURE_PRIVACY = 8  # bit 3 (kPrivacy)

# CameraAvSettingsUserLevelManagement (0x0552) attributes
ATTR_MPTZ_POSITION = 0
ATTR_MAX_PRESETS = 1
ATTR_MPTZ_PRESETS = 2
ATTR_ZOOM_MAX = 4
ATTR_TILT_MIN = 5
ATTR_TILT_MAX = 6
ATTR_PAN_MIN = 7
ATTR_PAN_MAX = 8
ATTR_MOVEMENT_STATE = 9

# CameraAvSettingsUserLevelManagement FeatureMap bits
FEATURE_MPAN = 2
FEATURE_MTILT = 4
FEATURE_MZOOM = 8
FEATURE_MPRESETS = 16

DEFAULT_SCAN_INTERVAL = 30
# A full turn takes several seconds and the camera answers Busy until it ends.
DEFAULT_RETRY_ATTEMPTS = 10
DEFAULT_RETRY_DELAY = 1.5
# The camera reports its new position only 3-4 seconds after the motor stops.
POSITION_SETTLE_DELAY = 5
