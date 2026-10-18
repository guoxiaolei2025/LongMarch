-- V3：后台写操作审计表（P1 项）
-- 说明：仅追加写入，不参与业务查询；定期可按月归档或截断。
-- 执行：mysql -uroot -p long_march < sql/migration_v3.sql

CREATE TABLE IF NOT EXISTS `sys_audit_log` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `user_sub` VARCHAR(64) NOT NULL COMMENT '操作人（JWT sub）',
  `user_role` TINYINT NULL COMMENT '操作人角色 1管理员 2讲师 3学习者',
  `method` VARCHAR(8) NOT NULL COMMENT 'HTTP 方法',
  `path` VARCHAR(255) NOT NULL COMMENT '请求路径',
  `status_code` SMALLINT NOT NULL COMMENT '响应状态码',
  `client_ip` VARCHAR(64) NULL COMMENT '客户端 IP',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发生时间',
  PRIMARY KEY (`id`),
  KEY `idx_audit_created` (`created_at`),
  KEY `idx_audit_user` (`user_sub`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='后台写操作审计日志';
