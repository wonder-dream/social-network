"""统一管理环境配置、项目路径和问答声明。"""

from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

load_dotenv(override=False)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_OPENFLIGHTS_DIR = DATA_DIR / "raw" / "openflights"
RAW_WIKI_DIR = DATA_DIR / "raw" / "wiki"
PROCESSED_DIR = DATA_DIR / "processed"
EVAL_DIR = DATA_DIR / "eval"

MANDATORY_DISCLAIMER = (
    "本回答基于 OpenFlights 开源航线快照与中文维基百科公开资料，"
    "仅供民航知识科普与航线网络分析参考，实际航班时刻、执飞机型与票务请以航空公司官网实时查询为准。"
)


class Settings(BaseSettings):
    """环境变量优先于 .env，凭据不在配置摘要中显示。"""

    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = Field(default="", repr=False)
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = "deepseek-chat"
    wikipedia_user_agent: str = (
        "AviationKGCourseProject/0.1 (contact: aviation-kg-course@example.com)"
    )
    openflights_snapshot_date: str = "2014-06 (OpenFlights historical routes snapshot)"
