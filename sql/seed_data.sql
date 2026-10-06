-- ============================================================
-- 红军长征足迹数字展系统 初始数据种子脚本
-- 内容：中央红军长征 起点 / 核心战斗节点 / 终点（共 9 个点位 + 中英双语文本）
-- 说明：经纬度为常用近似坐标，正式上线前请在后台地图预览中微调偏移
-- 幂等：先清空节点及多语言表，再插入，可重复执行
-- 前置：需先执行 init_schema.sql 完成建库建表
-- 执行方式：mysql -u root -p < seed_data.sql
-- ============================================================

USE long_march;

DELETE FROM long_march_node_lang;
DELETE FROM long_march_node;

-- ------------------------------------------------------------
-- 1. 地图点位（node_sort 按长征时间线排序）
--    node_type：1 起点 / 2 战斗 / 3 终点
-- ------------------------------------------------------------
INSERT INTO long_march_node (id, node_type, node_sort, longitude, latitude, icon_key, enable) VALUES
(1, 1, 1, 116.03300000, 25.88520000, 'node_start', 1),   -- 起点：江西瑞金
(2, 2, 2, 111.10000000, 25.90000000, 'node_battle', 1),  -- 湘江战役（广西全州/兴安一带）
(3, 2, 3, 107.40000000, 27.20000000, 'node_battle', 1),  -- 强渡乌江（贵州瓮安江界河）
(4, 2, 4, 106.06000000, 28.36000000, 'node_battle', 1),  -- 四渡赤水（贵州土城一带）
(5, 2, 5, 106.94000000, 28.13000000, 'node_battle', 1),  -- 娄山关战斗（贵州遵义）
(6, 2, 6, 102.63000000, 26.22000000, 'node_battle', 1),  -- 巧渡金沙江（云南禄劝皎平渡）
(7, 2, 7, 102.23000000, 29.91000000, 'node_battle', 1),  -- 飞夺泸定桥（四川泸定）
(8, 2, 8, 103.92000000, 34.10000000, 'node_battle', 1),  -- 激战腊子口（甘肃迭部）
(9, 3, 9, 108.17000000, 36.92000000, 'node_end', 1);     -- 终点：陕西吴起镇

-- ------------------------------------------------------------
-- 2. 点位多语言文本（zh-CN）
-- ------------------------------------------------------------
INSERT INTO long_march_node_lang (node_id, lang_code, node_name, brief_desc) VALUES
(1, 'zh-CN', '瑞金', '中央红军长征出发地'),
(2, 'zh-CN', '湘江战役', '长征中最惨烈的一战，突破敌人第四道封锁线'),
(3, 'zh-CN', '强渡乌江', '突破乌江天险，打开进军遵义的道路'),
(4, 'zh-CN', '四渡赤水', '毛泽东军事指挥的得意之笔，摆脱敌人围追堵截'),
(5, 'zh-CN', '娄山关战斗', '二渡赤水后攻克天险娄山关，再取遵义'),
(6, 'zh-CN', '巧渡金沙江', '巧渡金沙江，跳出敌人的包围圈'),
(7, 'zh-CN', '飞夺泸定桥', '强渡大渡河、飞夺泸定桥，突破天险'),
(8, 'zh-CN', '激战腊子口', '突破腊子口天险，打开北上陕甘通道'),
(9, 'zh-CN', '吴起镇', '中央红军长征胜利落脚点');

-- ------------------------------------------------------------
-- 3. 点位多语言文本（en-US）
-- ------------------------------------------------------------
INSERT INTO long_march_node_lang (node_id, lang_code, node_name, brief_desc) VALUES
(1, 'en-US', 'Ruijin', 'Departure point of the Long March'),
(2, 'en-US', 'Battle of the Xiang River', 'The bloodiest battle of the Long March, breaking the 4th blockade line'),
(3, 'en-US', 'Forcing the Wujiang River', 'Breaking the Wujiang natural barrier, opening the way to Zunyi'),
(4, 'en-US', 'Crossing the Chishui River Four Times', 'Masterstroke of Mao Zedong\'s military command, escaping enemy encirclement'),
(5, 'en-US', 'Battle of Loushanguan', 'Capturing the Loushanguan pass after the second Chishui crossing, retaking Zunyi'),
(6, 'en-US', 'Crossing the Jinsha River', 'Cleverly crossing the Jinsha River, breaking out of the enemy encirclement'),
(7, 'en-US', 'Capture of Luding Bridge', 'Forcing the Dadu River and capturing Luding Bridge, breaking the natural barrier'),
(8, 'en-US', 'Battle of Lazikou', 'Breaking through the Lazikou pass, opening the road to northern Shaanxi'),
(9, 'en-US', 'Wuqi Town', 'Victorious end point of the Central Red Army Long March');

-- ============================================================
-- 种子数据完成：9 个点位 + 18 条多语言文本。
-- ============================================================
