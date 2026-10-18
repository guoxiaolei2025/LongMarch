from pydantic_settings import BaseSettings, SettingsConfigDict

# 开发期默认密钥：非 debug 模式下若仍使用该值，应用将拒绝启动（防止 JWT 被伪造）
DEFAULT_DEV_SECRET = "long-march-dev-secret-change-me"


class Settings(BaseSettings):
    """应用配置，从环境变量 / .env 读取。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Long March Digital Exhibition"
    app_version: str = "0.1.0"
    debug: bool = False

    database_url: str = (
        "mysql+pymysql://root:password@localhost:3306/long_march?charset=utf8mb4"
    )

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # 认证（JWT HS256）。生产部署务必通过环境变量覆盖 secret_key
    secret_key: str = DEFAULT_DEV_SECRET
    # 令牌有效期：默认 12 小时（覆盖一个开馆日；过长会放大令牌泄露风险）
    access_token_expire_minutes: int = 60 * 12
    # 非 debug 模式下若 secret_key 仍是开发默认值则拒绝启动
    require_secure_secret: bool = True

    # 接口限流（进程内令牌桶，单实例生效；多实例部署请改用网关限流）
    rate_limit_enabled: bool = True
    rate_limit_login_per_min: int = 10      # 登录/注册：每分钟每 IP
    rate_limit_expensive_per_min: int = 30  # TTS / LLM 等昂贵接口
    rate_limit_api_per_min: int = 300       # 其余 API 兜底

    # 安全响应头（CSP / X-Frame-Options 等）
    security_headers_enabled: bool = True

    # 素材上传（base64 JSON 通道，避免引入 python-multipart 依赖）
    upload_max_bytes: int = 8 * 1024 * 1024
    storage_backend: str = "local"  # local | oss（OSS 需公网部署时接入）
    oss_public_base: str = ""

    # 多实例化（P1-11）
    # redis_url 为空 → 单实例模式：限流与任务锁退回进程内实现
    redis_url: str = ""
    # inprocess：API 进程内跑 APScheduler；external：由 worker.py 单独运行（多实例推荐）
    scheduler_mode: str = "inprocess"

    # 对象存储（OSS / S3 兼容接口，SigV4 签名，无 SDK 依赖）
    oss_endpoint: str = ""            # 如 https://oss-cn-hangzhou.aliyuncs.com
    oss_region: str = "cn-hangzhou"
    oss_bucket: str = ""
    oss_access_key_id: str = ""
    oss_access_key_secret: str = ""
    oss_path_prefix: str = "long-march"

    # TTS 缓存保留文件数上限（超出按最近访问时间淘汰）
    tts_cache_max_files: int = 100

    # LLM 配置（llm-wiki 摄取/问答/出题/翻译）
    llm_api_base: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

    # llm-wiki 知识库仓库根目录（部署时指向挂载卷）
    wiki_root: str = "knowledge-base"

    # 问答引用范围（知识治理红线的开关）：
    #   wiki     —— 默认：只用经过人工审核的 wiki/ 权威层作答与引用，raw/ 仅作为摄取的原料；
    #   wiki_raw —— 允许把 raw/ 原始史料也纳入检索；此时回答与引用会显式标注「原始素材·未经审核」。
    kb_citation_scope: str = "wiki"


settings = Settings()
