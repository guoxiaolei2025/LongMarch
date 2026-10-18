-- V4：非路线战例支持（P1-7 打通人物-战役关联）
-- 背景：long_march_battle.node_id 原为 NOT NULL + UNIQUE，导致红二/红四/红二十五军等
--       不在中央红军长征路线图上的战例无法入库，人物"参与战役"只能覆盖 7 条路线战斗。
-- 改造：node_id 改为可空（UNIQUE 索引允许多个 NULL），并给战例增加自带名称列。
-- 执行：mysql -uroot -p long_march < sql/migration_v4.sql

-- 1) node_id 可空（重复执行安全）
--    注意：必须保留 UNSIGNED，否则与 long_march_node.id（BIGINT UNSIGNED）外键类型不兼容（ERROR 3780）
ALTER TABLE `long_march_battle`
  MODIFY COLUMN `node_id` BIGINT UNSIGNED NULL COMMENT '关联点位ID（非路线战例为空）';

-- 2) battle_name_zh（幂等）
SET @c := (SELECT COUNT(*) FROM information_schema.columns
           WHERE table_schema = DATABASE() AND table_name = 'long_march_battle'
             AND column_name = 'battle_name_zh');
SET @s := IF(@c = 0,
  'ALTER TABLE `long_march_battle` ADD COLUMN `battle_name_zh` VARCHAR(128) NULL COMMENT ''战例名称（中文，非路线战例用）'' AFTER `node_id`',
  'SELECT 1');
PREPARE stmt FROM @s; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 3) battle_name_en（幂等）
SET @c := (SELECT COUNT(*) FROM information_schema.columns
           WHERE table_schema = DATABASE() AND table_name = 'long_march_battle'
             AND column_name = 'battle_name_en');
SET @s := IF(@c = 0,
  'ALTER TABLE `long_march_battle` ADD COLUMN `battle_name_en` VARCHAR(128) NULL COMMENT ''战例名称（英文）'' AFTER `battle_name_zh`',
  'SELECT 1');
PREPARE stmt FROM @s; EXECUTE stmt; DEALLOCATE PREPARE stmt;
