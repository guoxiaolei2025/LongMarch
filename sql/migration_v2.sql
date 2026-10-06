-- ============================================================
-- 红军长征足迹数字展系统 数据库迁移脚本 V2
-- 关联：《待优化清单》P0-1 用户权限、P0-3 历史配图、P1-4 闯关证书、
--       P2-9 知识库人工审核、P3-16 视频双语字幕、A09 系统设置
-- 适用：MySQL 8.0+（在 init_schema.sql 之后执行）
-- 执行方式：mysql -u root -p < migration_v2.sql
-- 特性：可重复执行（幂等：CREATE TABLE IF NOT EXISTS + information_schema 守卫 ALTER）
-- ============================================================

USE long_march;

-- ------------------------------------------------------------
-- 1. 用户账号表 sys_user（管理员 / 讲师 / 研学学习者统一账号体系）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sys_user (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL UNIQUE COMMENT '登录账号',
  password_hash VARCHAR(255) NOT NULL COMMENT 'PBKDF2-SHA256 密码哈希',
  nickname VARCHAR(64) COMMENT '昵称/姓名',
  role TINYINT NOT NULL DEFAULT 3 COMMENT '1管理员 2讲师 3研学学习者',
  enable TINYINT DEFAULT 1 COMMENT '0禁用 1启用',
  last_login_at DATETIME COMMENT '最近登录时间',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_user_role(role)
) COMMENT='用户账号表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 2. 闯关进度表 user_exam_progress（P1-4 闯关模式）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_exam_progress (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  user_id VARCHAR(128) NOT NULL COMMENT '用户标识（登录用户 u{id} / 游客 guest-xxx）',
  level_key VARCHAR(64) NOT NULL COMMENT '关卡标识',
  status TINYINT DEFAULT 0 COMMENT '0未解锁 1已解锁 2已通关',
  best_score INT DEFAULT 0 COMMENT '最好成绩（答对题数）',
  total INT DEFAULT 0 COMMENT '关卡题目总数',
  passed_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_user_level(user_id, level_key),
  INDEX idx_user_id(user_id)
) COMMENT='用户闯关进度表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 3. 研学电子证书表 exam_certificate（P1-4）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS exam_certificate (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  cert_no VARCHAR(64) NOT NULL UNIQUE COMMENT '证书编号',
  user_id VARCHAR(128) NOT NULL,
  user_name VARCHAR(64) COMMENT '证书署名',
  lang_code VARCHAR(16) DEFAULT 'zh-CN' COMMENT '证书语言',
  mode VARCHAR(32) DEFAULT 'level' COMMENT 'level闯关 practice练习',
  total_score INT DEFAULT 0,
  total_questions INT DEFAULT 0,
  accuracy DECIMAL(5,2) COMMENT '正确率百分比',
  levels_passed INT DEFAULT 0,
  issued_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_user_id(user_id)
) COMMENT='研学电子证书表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 4. 知识库待审核变更表 knowledge_review（P2-9 人工审核 diff）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_review (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  task_id BIGINT UNSIGNED COMMENT '关联 knowledge_crawl_task.id',
  source_url VARCHAR(1024),
  source_name VARCHAR(255),
  title VARCHAR(255) COMMENT '摄取主题',
  summary TEXT COMMENT '变更摘要',
  diff_text LONGTEXT COMMENT 'unified diff 文本',
  pending_dir VARCHAR(255) COMMENT '待审快照目录（相对 knowledge-base）',
  page_count INT DEFAULT 0 COMMENT '涉及页面数',
  status TINYINT DEFAULT 0 COMMENT '0待审核 1已通过 2已驳回',
  reviewer VARCHAR(64),
  review_note TEXT,
  reviewed_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_review_status(status),
  CONSTRAINT fk_review_task FOREIGN KEY (task_id) REFERENCES knowledge_crawl_task(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='知识库摄取待审核变更表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 5. 系统配置表 sys_config（A09 基础配置 + 多语言文本维护）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sys_config (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  cfg_key VARCHAR(64) NOT NULL UNIQUE,
  cfg_value LONGTEXT,
  remark VARCHAR(255),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0
) COMMENT='系统配置表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 6. resource_asset 扩展：双语标题/说明 + 双语字幕（P0-3 / P3-16）
--    MySQL 8.0 不支持 ADD COLUMN IF NOT EXISTS，用 information_schema 守卫
-- ------------------------------------------------------------
SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'resource_asset' AND COLUMN_NAME = 'name_zh') = 0,
  'ALTER TABLE resource_asset ADD COLUMN name_zh VARCHAR(255) NULL COMMENT ''中文标题''',
  'DO 0');
PREPARE s FROM @ddl; EXECUTE s; DEALLOCATE PREPARE s;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'resource_asset' AND COLUMN_NAME = 'name_en') = 0,
  'ALTER TABLE resource_asset ADD COLUMN name_en VARCHAR(255) NULL COMMENT ''英文标题''',
  'DO 0');
PREPARE s FROM @ddl; EXECUTE s; DEALLOCATE PREPARE s;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'resource_asset' AND COLUMN_NAME = 'desc_zh') = 0,
  'ALTER TABLE resource_asset ADD COLUMN desc_zh TEXT NULL COMMENT ''中文说明''',
  'DO 0');
PREPARE s FROM @ddl; EXECUTE s; DEALLOCATE PREPARE s;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'resource_asset' AND COLUMN_NAME = 'desc_en') = 0,
  'ALTER TABLE resource_asset ADD COLUMN desc_en TEXT NULL COMMENT ''英文说明''',
  'DO 0');
PREPARE s FROM @ddl; EXECUTE s; DEALLOCATE PREPARE s;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'resource_asset' AND COLUMN_NAME = 'subtitle_zh_url') = 0,
  'ALTER TABLE resource_asset ADD COLUMN subtitle_zh_url VARCHAR(512) NULL COMMENT ''中文字幕地址''',
  'DO 0');
PREPARE s FROM @ddl; EXECUTE s; DEALLOCATE PREPARE s;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'resource_asset' AND COLUMN_NAME = 'subtitle_en_url') = 0,
  'ALTER TABLE resource_asset ADD COLUMN subtitle_en_url VARCHAR(512) NULL COMMENT ''英文字幕地址''',
  'DO 0');
PREPARE s FROM @ddl; EXECUTE s; DEALLOCATE PREPARE s;

-- ------------------------------------------------------------
-- 7. 种子数据：账号（默认密码见 README「默认账号」一节，上线前必须修改）
--    - admin   / Admin@123456   ：管理员（role=1）
--    - teacher / Admin@123456   ：讲师（role=2）
--    - learner / Learner@123456 ：研学学习者测试账号（role=3），**保留不删除**，
--      便于在无注册流程的情况下直接体验答题闯关/错题本/证书等学习者功能
--    昵称统一与 username 一致（Admin/Teacher/Learner）：中英双语界面下都不出现中文，
--    也避免"昵称与角色同名"的冗余（角色由顶栏徽章单独展示）。
-- ------------------------------------------------------------
INSERT IGNORE INTO sys_user (username, password_hash, nickname, role, enable)
VALUES ('admin',
        'pbkdf2_sha256$120000$fd651f163e8e40d86461a5bf59c60828$7b077b0c676331bcd8b393c9786ad18a05e17e132618b4ffb70fa2a264b5e232',
        'Admin', 1, 1);
INSERT IGNORE INTO sys_user (username, password_hash, nickname, role, enable)
VALUES ('teacher',
        'pbkdf2_sha256$120000$fd651f163e8e40d86461a5bf59c60828$7b077b0c676331bcd8b393c9786ad18a05e17e132618b4ffb70fa2a264b5e232',
        'Teacher', 2, 1);
INSERT IGNORE INTO sys_user (username, password_hash, nickname, role, enable)
VALUES ('learner',
        'pbkdf2_sha256$120000$4337a4113fb497a56d79d119a74171fc$fbf98fe853b66352f383cc44a2da1a8c47910fc84a184ce1b5dfcfebc7c9168e',
        'Learner', 3, 1);

-- 已存在库的昵称迁移（INSERT IGNORE 不会更新旧行）：仅当仍是旧种子昵称时改写，
-- 避免覆盖管理员自行设置的昵称；可重复执行。
UPDATE sys_user SET nickname = 'Admin'   WHERE username = 'admin'   AND nickname = '系统管理员';
UPDATE sys_user SET nickname = 'Teacher' WHERE username = 'teacher' AND nickname = '示范讲师';
UPDATE sys_user SET nickname = 'Learner' WHERE username = 'learner' AND nickname = '研学测试学习者';

-- ------------------------------------------------------------
-- 8. 种子数据：系统配置（A09）
-- ------------------------------------------------------------
INSERT IGNORE INTO sys_config (cfg_key, cfg_value, remark) VALUES
  ('site.name.zh', '红军长征足迹数字展', '站点名称（中文）'),
  ('site.name.en', 'Long March Digital Exhibition', '站点名称（英文）'),
  ('site.footer.zh', '史料来源：中央党史和文献研究院、中国军网（解放军报）等权威公开史料', '页脚说明（中文）'),
  ('site.footer.en', 'Sources: authoritative public materials from Party history and PLA official media', '页脚说明（英文）'),
  ('exam.pass_score', '80', '闯关通过分数（百分比）'),
  ('exam.certificate.title.zh', '红军长征研学电子证书', '证书标题（中文）'),
  ('exam.certificate.title.en', 'Long March Study E-Certificate', '证书标题（英文）');

-- ------------------------------------------------------------
-- 9. 种子数据：战斗影视片段素材（含双语字幕，P3-16）
--    视频文件位于 frontend/public/videos/，字幕位于 frontend/public/subtitles/
--    注：当前为占位片段，接入真实授权纪录片后仅需替换 asset_url
--    resource_asset.asset_url 未建唯一索引（超长字段），用 WHERE NOT EXISTS 保证幂等
-- ------------------------------------------------------------
INSERT INTO resource_asset
  (asset_type, asset_url, asset_name, name_zh, name_en, desc_zh, desc_en,
   subtitle_zh_url, subtitle_en_url, copyright_desc, audit_status, duration)
SELECT 3, '/videos/xiangjiang.mp4', '湘江战役片段',
   '《血战湘江》精彩片段', 'Bloody Battle at Xiang River',
   '1934年11月，中央红军与国民党军在湘江两岸展开殊死血战',
   'Nov 1934: the desperate battle on both banks of the Xiang River',
   '/subtitles/xiangjiang.zh.vtt', '/subtitles/xiangjiang.en.vtt',
   '占位片段，待替换为公有领域/官方授权影像', 1, 0
FROM DUAL WHERE NOT EXISTS (
  SELECT 1 FROM resource_asset WHERE asset_url = '/videos/xiangjiang.mp4');

INSERT INTO resource_asset
  (asset_type, asset_url, asset_name, name_zh, name_en, desc_zh, desc_en,
   subtitle_zh_url, subtitle_en_url, copyright_desc, audit_status, duration)
SELECT 3, '/videos/chishui.mp4', '四渡赤水片段',
   '《四渡赤水》纪录片片段', 'Four Crossings of Chishui',
   '毛泽东军事指挥的得意之笔，三万红军摆脱四十万围追堵截',
   'Mao''s masterstroke: 30,000 Red Army broke out of a 400,000-strong encirclement',
   '/subtitles/chishui.zh.vtt', '/subtitles/chishui.en.vtt',
   '占位片段，待替换为公有领域/官方授权影像', 1, 0
FROM DUAL WHERE NOT EXISTS (
  SELECT 1 FROM resource_asset WHERE asset_url = '/videos/chishui.mp4');

INSERT INTO resource_asset
  (asset_type, asset_url, asset_name, name_zh, name_en, desc_zh, desc_en,
   subtitle_zh_url, subtitle_en_url, copyright_desc, audit_status, duration)
SELECT 3, '/videos/loushanguan.mp4', '娄山关战斗片段',
   '《雄关漫道》娄山关战斗片段', 'Loushanguan Pass Battle',
   '娄山关一战，取得长征以来最大胜利',
   'The greatest victory since the Long March began',
   '/subtitles/loushanguan.zh.vtt', '/subtitles/loushanguan.en.vtt',
   '占位片段，待替换为公有领域/官方授权影像', 1, 0
FROM DUAL WHERE NOT EXISTS (
  SELECT 1 FROM resource_asset WHERE asset_url = '/videos/loushanguan.mp4');

INSERT INTO resource_asset
  (asset_type, asset_url, asset_name, name_zh, name_en, desc_zh, desc_en,
   subtitle_zh_url, subtitle_en_url, copyright_desc, audit_status, duration)
SELECT 3, '/videos/ludingqiao.mp4', '飞夺泸定桥片段',
   '《飞夺泸定桥》经典片段', 'Capturing Luding Bridge',
   '22名勇士冒着枪林弹雨，攀着13根铁索冲锋',
   '22 commandos stormed across 13 iron chains under heavy fire',
   '/subtitles/ludingqiao.zh.vtt', '/subtitles/ludingqiao.en.vtt',
   '占位片段，待替换为公有领域/官方授权影像', 1, 0
FROM DUAL WHERE NOT EXISTS (
  SELECT 1 FROM resource_asset WHERE asset_url = '/videos/ludingqiao.mp4');

-- 清理历史重复行：早期版本重复执行会按 asset_url 产生冗余素材与关联（asset_url 无唯一索引）
-- 顺序必须是先删重复关联、再删重复素材（受 fk_battle_rel_asset RESTRICT 约束）
DELETE r FROM battle_resource_rel r
JOIN resource_asset a ON a.id = r.asset_id
JOIN (
  SELECT MIN(id) AS keep_id, asset_url
  FROM resource_asset
  WHERE asset_type = 3 AND is_deleted = 0
  GROUP BY asset_url
) k ON k.asset_url = a.asset_url AND a.id <> k.keep_id
WHERE r.rel_type = 3;

DELETE a FROM resource_asset a
JOIN (
  SELECT MIN(id) AS keep_id, asset_url
  FROM resource_asset
  WHERE asset_type = 3 AND is_deleted = 0
  GROUP BY asset_url
) k ON k.asset_url = a.asset_url AND a.id <> k.keep_id
WHERE a.asset_type = 3;

-- 建立 战斗 → 影视片段 关联（rel_type=3）；素材 id 取去重后的最小 id，保证幂等
INSERT IGNORE INTO battle_resource_rel (battle_id, asset_id, rel_type, sort)
SELECT b.id, a.id, 3, 0
FROM long_march_battle b
JOIN long_march_node n ON n.id = b.node_id
JOIN (
  SELECT MIN(id) AS id, asset_url FROM resource_asset
  WHERE asset_type = 3 AND is_deleted = 0 GROUP BY asset_url
) a ON a.asset_url = '/videos/xiangjiang.mp4'
WHERE n.id = 2;

INSERT IGNORE INTO battle_resource_rel (battle_id, asset_id, rel_type, sort)
SELECT b.id, a.id, 3, 0
FROM long_march_battle b
JOIN long_march_node n ON n.id = b.node_id
JOIN (
  SELECT MIN(id) AS id, asset_url FROM resource_asset
  WHERE asset_type = 3 AND is_deleted = 0 GROUP BY asset_url
) a ON a.asset_url = '/videos/chishui.mp4'
WHERE n.id = 4;

INSERT IGNORE INTO battle_resource_rel (battle_id, asset_id, rel_type, sort)
SELECT b.id, a.id, 3, 0
FROM long_march_battle b
JOIN long_march_node n ON n.id = b.node_id
JOIN (
  SELECT MIN(id) AS id, asset_url FROM resource_asset
  WHERE asset_type = 3 AND is_deleted = 0 GROUP BY asset_url
) a ON a.asset_url = '/videos/loushanguan.mp4'
WHERE n.id = 5;

INSERT IGNORE INTO battle_resource_rel (battle_id, asset_id, rel_type, sort)
SELECT b.id, a.id, 3, 0
FROM long_march_battle b
JOIN long_march_node n ON n.id = b.node_id
JOIN (
  SELECT MIN(id) AS id, asset_url FROM resource_asset
  WHERE asset_type = 3 AND is_deleted = 0 GROUP BY asset_url
) a ON a.asset_url = '/videos/ludingqiao.mp4'
WHERE n.id = 7;

-- ------------------------------------------------------------
-- 10. 数据校验（迁移后可自查；正常应输出 4 行、每行 1 条素材、4 条关联）
-- ------------------------------------------------------------
SELECT '视频素材数量' AS check_item, COUNT(*) AS value
FROM resource_asset WHERE asset_type = 3 AND is_deleted = 0
UNION ALL
SELECT '视频素材关联数量', COUNT(*) FROM battle_resource_rel WHERE rel_type = 3;

-- ============================================================
-- 迁移结束。新增 5 张表、resource_asset 扩展 6 列、种子管理员/配置/视频素材。
-- ============================================================
