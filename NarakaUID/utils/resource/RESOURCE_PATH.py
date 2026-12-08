from gsuid_core.data_store import get_res_path

MAIN_PATH = get_res_path("NarakaUID")
SESSION_PATH = MAIN_PATH / "session.json"
ASSET_PATH = MAIN_PATH / "assets"
BASE_ASSET_PATH = ASSET_PATH / "base"
