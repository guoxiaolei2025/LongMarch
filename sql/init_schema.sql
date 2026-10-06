-- ============================================================
-- 红军长征足迹数字展系统 数据库初始化脚本
-- 适用：MySQL 8.0+    字符集：utf8mb4
-- 表数量：16 张业务表（含索引、外键）
-- 外键策略：统一 ON DELETE RESTRICT / ON UPDATE RESTRICT
--           （配合逻辑删除 is_deleted，防止物理误删被引用数据）
-- 建表顺序：先建无外键依赖的表，再建有外键依赖的表
-- 执行方式：mysql -u root -p < init_schema.sql
-- 关联文档：《红军长征足迹数字展系统-数据库设计文档.md》
-- ============================================================

CREATE DATABASE IF NOT EXISTS long_march
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

USE long_march;

-- ------------------------------------------------------------
-- 1. 长征节点表：地图上所有点位（起点/战斗/终点）
-- ------------------------------------------------------------
CREATE TABLE long_march_node (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT COMMENT '节点ID',
  node_type TINYINT NOT NULL COMMENT '节点类型：1起点，2战斗，3终点',
  node_sort INT NOT NULL COMMENT '时间顺序，用于路线动画播放顺序',
  longitude DECIMAL(12,8) NOT NULL COMMENT '经度',
  latitude DECIMAL(12,8) NOT NULL COMMENT '纬度',
  icon_key VARCHAR(64) COMMENT '地图点位图标标识',
  enable TINYINT DEFAULT 1 COMMENT '是否启用：0禁用，1启用',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  created_by VARCHAR(64) COMMENT '创建管理员账号',
  updated_by VARCHAR(64) COMMENT '更新管理员账号',
  is_deleted TINYINT DEFAULT 0 COMMENT '逻辑删除：0未删除，1已删除',
  INDEX idx_node_sort(node_sort),
  INDEX idx_node_type(node_type)
) COMMENT='长征地图点位表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 2. 节点多语言文本表
-- ------------------------------------------------------------
CREATE TABLE long_march_node_lang (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  node_id BIGINT UNSIGNED NOT NULL COMMENT '关联long_march_node.id',
  lang_code VARCHAR(16) NOT NULL COMMENT '语言编码：zh-CN / en-US',
  node_name VARCHAR(255) NOT NULL COMMENT '点位名称',
  brief_desc TEXT COMMENT '点位简短简介',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_node_lang(node_id, lang_code),
  INDEX idx_node_id(node_id),
  CONSTRAINT fk_node_lang_node FOREIGN KEY (node_id) REFERENCES long_march_node(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='点位多语言文本表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 3. 战斗详情主表
-- ------------------------------------------------------------
CREATE TABLE long_march_battle (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  node_id BIGINT UNSIGNED NOT NULL COMMENT '关联地图点位long_march_node.id',
  enemy_troop_num VARCHAR(128) COMMENT '敌方人数',
  our_troop_num VARCHAR(128) COMMENT '我方人数',
  enemy_equipment TEXT COMMENT '敌方装备情况',
  our_equipment TEXT COMMENT '我方装备情况',
  battle_start_date DATE COMMENT '战斗开始日期',
  battle_end_date DATE COMMENT '战斗结束日期',
  enable TINYINT DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  updated_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_battle_node(node_id),
  INDEX idx_node_id(node_id),
  CONSTRAINT fk_battle_node FOREIGN KEY (node_id) REFERENCES long_march_node(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='战斗基础信息主表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 4. 战斗多语言详情表
-- ------------------------------------------------------------
CREATE TABLE long_march_battle_lang (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  battle_id BIGINT UNSIGNED NOT NULL COMMENT '关联long_march_battle.id',
  lang_code VARCHAR(16) NOT NULL,
  story_summary TEXT NOT NULL COMMENT '战斗故事梗概',
  battle_process LONGTEXT NOT NULL COMMENT '战斗详细过程',
  battle_significance LONGTEXT NOT NULL COMMENT '长征中历史作用与意义',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_battle_lang(battle_id, lang_code),
  INDEX idx_battle_id(battle_id),
  CONSTRAINT fk_battle_lang_battle FOREIGN KEY (battle_id) REFERENCES long_march_battle(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='战斗多语言文本详情' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 5. 素材资源表：统一管理图片/音频/视频
-- （提前创建：诗词表、战斗素材关联表均引用本表）
-- ------------------------------------------------------------
CREATE TABLE resource_asset (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  asset_type TINYINT NOT NULL COMMENT '1图片，2音频，3视频',
  asset_url VARCHAR(1024) NOT NULL COMMENT '素材访问地址',
  asset_name VARCHAR(255) COMMENT '素材名称',
  copyright_desc TEXT COMMENT '版权说明，来源标注',
  audit_status TINYINT NOT NULL COMMENT '0待审核，1审核通过，2驳回',
  file_size BIGINT COMMENT '文件大小byte',
  duration INT COMMENT '音视频时长，单位秒',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_asset_type(asset_type),
  INDEX idx_audit_status(audit_status)
) COMMENT='素材资源表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 6. 诗词表：关联战斗节点，毛泽东长征诗词
-- ------------------------------------------------------------
CREATE TABLE long_march_poem (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  battle_id BIGINT UNSIGNED COMMENT '关联战斗ID，可为null',
  lang_code VARCHAR(16) NOT NULL,
  poem_title VARCHAR(255) NOT NULL COMMENT '诗词标题',
  poem_content LONGTEXT NOT NULL COMMENT '诗词正文',
  poem_note TEXT COMMENT '注释解读',
  audio_id BIGINT UNSIGNED COMMENT '关联语音素材resource_asset.id',
  enable TINYINT DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_battle_id(battle_id),
  INDEX idx_audio_id(audio_id),
  CONSTRAINT fk_poem_battle FOREIGN KEY (battle_id) REFERENCES long_march_battle(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_poem_audio FOREIGN KEY (audio_id) REFERENCES resource_asset(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='长征诗词表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 7. 长征人物表
-- ------------------------------------------------------------
CREATE TABLE long_march_person (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  avatar_url VARCHAR(512) COMMENT '人物肖像图片地址',
  birth_date VARCHAR(64) COMMENT '生卒年月',
  native_place VARCHAR(255) COMMENT '籍贯',
  duty VARCHAR(128) COMMENT '职务',
  troop VARCHAR(255) COMMENT '所属部队',
  enable TINYINT DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  updated_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0
) COMMENT='长征人物基础表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 8. 人物多语言详情表
-- ------------------------------------------------------------
CREATE TABLE long_march_person_lang (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  person_id BIGINT UNSIGNED NOT NULL COMMENT '关联long_march_person.id',
  lang_code VARCHAR(16) NOT NULL,
  person_name VARCHAR(255) NOT NULL,
  life_brief LONGTEXT COMMENT '生平简介',
  march_story LONGTEXT COMMENT '长征期间事迹',
  history_evaluation TEXT COMMENT '历史评价',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_person_lang(person_id, lang_code),
  INDEX idx_person_id(person_id),
  CONSTRAINT fk_person_lang_person FOREIGN KEY (person_id) REFERENCES long_march_person(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='人物多语言文本' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 9. 人物-战斗关联表（多对多）
-- ------------------------------------------------------------
CREATE TABLE long_march_person_battle_rel (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  person_id BIGINT UNSIGNED NOT NULL,
  battle_id BIGINT UNSIGNED NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_person_battle(person_id, battle_id),
  INDEX idx_person_id(person_id),
  INDEX idx_battle_id(battle_id),
  CONSTRAINT fk_rel_person FOREIGN KEY (person_id) REFERENCES long_march_person(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_rel_battle FOREIGN KEY (battle_id) REFERENCES long_march_battle(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='人物与战斗关联表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 10. 战斗素材关联表
-- ------------------------------------------------------------
CREATE TABLE battle_resource_rel (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  battle_id BIGINT UNSIGNED NOT NULL,
  asset_id BIGINT UNSIGNED NOT NULL,
  rel_type TINYINT NOT NULL COMMENT '1历史图片，2战斗讲解音频，3影视片段视频',
  sort INT DEFAULT 0 COMMENT '排序',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_battle_asset(battle_id, asset_id, rel_type),
  INDEX idx_battle_id(battle_id),
  INDEX idx_asset_id(asset_id),
  CONSTRAINT fk_battle_rel_battle FOREIGN KEY (battle_id) REFERENCES long_march_battle(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_battle_rel_asset FOREIGN KEY (asset_id) REFERENCES resource_asset(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='战斗关联素材' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 11. 研学题库主表
-- ------------------------------------------------------------
CREATE TABLE exam_question (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  question_type TINYINT NOT NULL COMMENT '1单选，2多选，3判断',
  battle_id BIGINT UNSIGNED COMMENT '关联战斗节点，可选',
  person_id BIGINT UNSIGNED COMMENT '关联人物，可选',
  difficulty TINYINT DEFAULT 1 COMMENT '难度1-3',
  audit_status TINYINT NOT NULL COMMENT '0待审核，1已审核，2驳回',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_battle_id(battle_id),
  INDEX idx_person_id(person_id),
  INDEX idx_audit_status(audit_status),
  CONSTRAINT fk_question_battle FOREIGN KEY (battle_id) REFERENCES long_march_battle(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_question_person FOREIGN KEY (person_id) REFERENCES long_march_person(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='研学题目主表' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 12. 题目多语言表
-- ------------------------------------------------------------
CREATE TABLE exam_question_lang (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  question_id BIGINT UNSIGNED NOT NULL,
  lang_code VARCHAR(16) NOT NULL,
  question_title TEXT NOT NULL COMMENT '题干',
  answer_explain LONGTEXT COMMENT '答案解析，可跳转史料',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  UNIQUE KEY uk_q_lang(question_id, lang_code),
  INDEX idx_question_id(question_id),
  CONSTRAINT fk_q_lang_question FOREIGN KEY (question_id) REFERENCES exam_question(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='题目多语言文本' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 13. 题目选项表
-- ------------------------------------------------------------
CREATE TABLE exam_question_option (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  question_id BIGINT UNSIGNED NOT NULL,
  lang_code VARCHAR(16) NOT NULL,
  option_key CHAR(1) NOT NULL COMMENT 'A/B/C/D',
  option_text TEXT NOT NULL COMMENT '选项文本',
  is_correct TINYINT DEFAULT 0 COMMENT '0错误，1正确',
  sort INT DEFAULT 0,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_question_id(question_id),
  CONSTRAINT fk_option_question FOREIGN KEY (question_id) REFERENCES exam_question(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='题目选项' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 14. 用户答题记录表
-- ------------------------------------------------------------
CREATE TABLE user_exam_record (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  user_id VARCHAR(128) NOT NULL COMMENT '用户标识，游客可使用临时ID',
  question_id BIGINT UNSIGNED NOT NULL,
  user_answer VARCHAR(128) COMMENT '用户选择答案',
  is_right TINYINT COMMENT '是否答对0/1',
  create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_user_id(user_id),
  INDEX idx_question_id(question_id),
  CONSTRAINT fk_record_question FOREIGN KEY (question_id) REFERENCES exam_question(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) COMMENT='用户答题记录' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 15. LLM知识库采集任务表
-- ------------------------------------------------------------
CREATE TABLE knowledge_crawl_task (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  source_url VARCHAR(1024) NOT NULL COMMENT '权威史料来源地址',
  source_name VARCHAR(255) COMMENT '来源名称：党史网/学习强国等',
  task_status TINYINT NOT NULL COMMENT '0待执行，1采集中，2待人工审核，3已生效，4驳回',
  conflict_alert TINYINT DEFAULT 0 COMMENT '0无冲突，1发现史实冲突，需要人工复核',
  crawl_result TEXT COMMENT 'LLM 摄取后生成的 wiki 页面摘要/变更说明',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  created_by VARCHAR(64),
  is_deleted TINYINT DEFAULT 0,
  INDEX idx_task_status(task_status)
) COMMENT='知识库素材采集任务' ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 16. 管理员账号表
-- ------------------------------------------------------------
CREATE TABLE sys_admin (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  real_name VARCHAR(64),
  role TINYINT NOT NULL COMMENT '1超级管理员，2素材审核管理员',
  enable TINYINT DEFAULT 1,
  last_login_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  is_deleted TINYINT DEFAULT 0
) COMMENT='后台管理员账号' ENGINE=InnoDB;

-- ============================================================
-- 脚本结束。共 16 张表、15 个外键约束、26 个二级索引/唯一键。
-- ============================================================
