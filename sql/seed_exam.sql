-- ============================================================
-- 红军长征足迹数字展系统 答题研学题库种子脚本
-- 20 题：长征常识 3 + 7 场战斗 14 + 人物 3；中英双语；全部已审核
-- 题型：1 单选 / 3 判断（判断题选项 A=正确/True，B=错误/False）
-- 幂等：可重复执行
-- ============================================================

USE long_march;

DELETE FROM exam_question_option;
DELETE FROM exam_question_lang;
DELETE FROM exam_question;

-- ------------------------------------------------------------
-- 1. 题目主表（question_type: 1单选 3判断；difficulty 1-3；audit_status=1 已审核）
-- battle_id 对应：2湘江 3乌江 4四渡赤水 5娄山关 6金沙江 7泸定桥 8腊子口
-- person_id 对应：1毛泽东 5刘伯承
-- ------------------------------------------------------------
INSERT INTO exam_question (id, question_type, battle_id, person_id, difficulty, audit_status, created_by) VALUES
-- 长征常识
(1,  1, NULL, NULL, 1, 1, 'seed'),
(2,  1, NULL, NULL, 2, 1, 'seed'),
(3,  3, NULL, NULL, 1, 1, 'seed'),
-- 湘江战役
(4,  1, 2,    NULL, 2, 1, 'seed'),
(5,  3, 2,    NULL, 1, 1, 'seed'),
-- 强渡乌江
(6,  1, 3,    NULL, 1, 1, 'seed'),
(7,  3, 3,    NULL, 1, 1, 'seed'),
-- 四渡赤水
(8,  1, 4,    NULL, 2, 1, 'seed'),
(9,  1, 4,    NULL, 1, 1, 'seed'),
(10, 3, 4,    NULL, 2, 1, 'seed'),
-- 娄山关
(11, 1, 5,    NULL, 2, 1, 'seed'),
(12, 3, 5,    NULL, 1, 1, 'seed'),
-- 巧渡金沙江
(13, 1, 6,    NULL, 2, 1, 'seed'),
(14, 3, 6,    NULL, 1, 1, 'seed'),
-- 飞夺泸定桥
(15, 1, 7,    NULL, 1, 1, 'seed'),
(16, 3, 7,    NULL, 1, 1, 'seed'),
-- 腊子口
(17, 1, 8,    NULL, 2, 1, 'seed'),
(18, 3, 8,    NULL, 1, 1, 'seed'),
-- 人物
(19, 1, NULL, 1,    1, 1, 'seed'),
(20, 1, NULL, 5,    2, 1, 'seed');

-- ------------------------------------------------------------
-- 2. 题目多语言文本 zh-CN
-- ------------------------------------------------------------
INSERT INTO exam_question_lang (question_id, lang_code, question_title, answer_explain) VALUES
(1, 'zh-CN', '中央红军长征的出发地是哪里？',
 '1934年10月，中央红军从江西瑞金等地出发，开始长征。'),
(2, 'zh-CN', '红军长征胜利结束的标志是？',
 '1936年10月，红一、二、四方面军在甘肃会宁会师，标志长征胜利结束。'),
(3, 'zh-CN', '红军长征历时约两年，行程二万五千里。',
 '长征从1934年10月至1936年10月，中央红军行程约二万五千里。'),
(4, 'zh-CN', '湘江战役后，中央红军从出发时的8.6万人锐减至约多少人？',
 '湘江战役极为惨烈，中央红军由8.6万人锐减至3万余人。'),
(5, 'zh-CN', '湘江战役是长征中最为惨烈的战役之一。',
 '湘江战役红军损失过半，是长征最惨烈的战役之一。'),
(6, 'zh-CN', '红军强渡乌江后攻占的重镇是？',
 '1935年1月红军强渡乌江，随即攻占黔北重镇遵义。'),
(7, 'zh-CN', '突破乌江天险，为遵义会议的召开创造了条件。',
 '红军强渡乌江、占领遵义后，中共中央在此召开了遵义会议。'),
(8, 'zh-CN', '四渡赤水发生在哪几省交界地区？',
 '四渡赤水发生在四川、贵州、云南三省交界的赤水河流域。'),
(9, 'zh-CN', '指挥四渡赤水的红军领导人是？',
 '遵义会议后，毛泽东亲自指挥中央红军四渡赤水，摆脱围追堵截。'),
(10, 'zh-CN', '四渡赤水被毛泽东视为自己军事指挥的"得意之笔"。',
 '四渡赤水以少胜多、出奇制胜，是毛泽东军事指挥艺术的经典战例。'),
(11, 'zh-CN', '毛泽东《忆秦娥·娄山关》"雄关漫道真如铁"的下句是？',
 '原词：雄关漫道真如铁，而今迈步从头越。'),
(12, 'zh-CN', '娄山关战斗后，红军再度攻占遵义。',
 '1935年2月遵义战役中，红军再克娄山关、重占遵义。'),
(13, 'zh-CN', '巧渡金沙江之后，红军摆脱了哪股敌人的围追堵截？',
 '巧渡金沙江使红军摆脱了数十万国民党军的围追堵截，取得战略转移主动权。'),
(14, 'zh-CN', '红军巧渡金沙江的主要渡口是绞车渡（绞平渡）。',
 '1935年5月，红军以7条小船在绞车渡昼夜渡江，顺利渡过金沙江。'),
(15, 'zh-CN', '飞夺泸定桥时，红军突击队攀附的是什么？',
 '泸定桥是铁索桥，木板被敌军拆除，红军突击队攀着铁索匍匐前进。'),
(16, 'zh-CN', '泸定桥位于大渡河上。',
 '泸定桥横跨大渡河，是川藏交通要道。'),
(17, 'zh-CN', '突破腊子口后，红军进入了哪一地区？',
 '1935年9月突破腊子口后，红军进入甘南，打开了北上陕北的门户。'),
(18, 'zh-CN', '腊子口是川西北通往甘南的天险门户。',
 '腊子口两侧峻岭对峙，是川甘通道的咽喉。'),
(19, 'zh-CN', '遵义会议后确立在党中央和红军领导地位的是？',
 '遵义会议结束了"左"倾教条主义的错误领导，确立了毛泽东在党和红军的领导地位。'),
(20, 'zh-CN', '长征中兼任红军先遣队司令、指挥巧渡金沙江与飞夺泸定桥的是？',
 '刘伯承任红军总参谋长兼先遣队司令，为红军打开北上通道。');

-- ------------------------------------------------------------
-- 3. 题目多语言文本 en-US
-- ------------------------------------------------------------
INSERT INTO exam_question_lang (question_id, lang_code, question_title, answer_explain) VALUES
(1, 'en-US', 'Where did the Central Red Army set out on the Long March?',
 'In October 1934, the Central Red Army set out from Ruijin, Jiangxi.'),
(2, 'en-US', 'What marks the victorious conclusion of the Long March?',
 'In October 1936, the three main Red Army forces joined at Huining, Gansu.'),
(3, 'en-US', 'The Long March lasted about two years and covered 25,000 li.',
 'From October 1934 to October 1936, the Central Red Army marched about 25,000 li.'),
(4, 'en-US', 'After the Xiang River battle, the Central Red Army dropped from 86,000 to about how many?',
 'The battle was devastating: the army fell from 86,000 to about 30,000.'),
(5, 'en-US', 'The Xiang River battle was one of the bloodiest of the Long March.',
 'Over half the army was lost at the Xiang River.'),
(6, 'en-US', 'Which key town did the Red Army seize after crossing the Wujiang River?',
 'In January 1935, after crossing the Wujiang, the army seized Zunyi in northern Guizhou.'),
(7, 'en-US', 'Breaking through the Wujiang barrier made the Zunyi Conference possible.',
 'After taking Zunyi, the Central Committee held the Zunyi Conference.'),
(8, 'en-US', 'The four crossings of the Chishui River took place at the border of which provinces?',
 'They occurred along the Chishui at the junction of Sichuan, Guizhou and Yunnan.'),
(9, 'en-US', 'Who commanded the four crossings of the Chishui River?',
 'After the Zunyi Conference, Mao Zedong personally directed the operations.'),
(10, 'en-US', 'Mao Zedong called the Chishui crossings his proudest military masterpiece.',
 'Outnumbered and outmaneuvering the enemy, it is a classic of his command art.'),
(11, 'en-US', 'In "Remembering Qin\'e: Loushanguan", what follows "The strong pass is iron-like"?',
 'The next line: "Now we stride forward anew."'),
(12, 'en-US', 'After Loushanguan, the Red Army retook Zunyi.',
 'In the February 1935 Zunyi campaign, the army retook Loushanguan and Zunyi.'),
(13, 'en-US', 'By cleverly crossing the Jinsha River, the Red Army shook off whom?',
 'They broke free from the encirclement of tens of thousands of KMT troops.'),
(14, 'en-US', 'The main crossing point at the Jinsha River was Jiaochedu.',
 'In May 1935, using seven small boats, the army crossed day and night at Jiaochedu.'),
(15, 'en-US', 'What did the assault troops cling to at Luding Bridge?',
 'The planks had been removed; commandos crawled along the iron chains.'),
(16, 'en-US', 'Luding Bridge spans the Dadu River.',
 'Luding Bridge crosses the Dadu River on the Sichuan-Tibet route.'),
(17, 'en-US', 'After breaking through Lazikou, the Red Army entered which region?',
 'In September 1935, breaking Lazikou opened the way into southern Gansu.'),
(18, 'en-US', 'Lazikou was the natural gateway from northwestern Sichuan to southern Gansu.',
 'Flanked by steep ridges, Lazikou was the throat of the Sichuan-Gansu route.'),
(19, 'en-US', 'Who emerged as the leader of the Party and army after the Zunyi Conference?',
 'The conference ended the erroneous line and established Mao Zedong\'s leadership.'),
(20, 'en-US', 'Who commanded the vanguard at the Jinsha crossing and Luding Bridge?',
 'Liu Bocheng, Chief of Staff and vanguard commander, opened the northward route.');

-- ------------------------------------------------------------
-- 4. 选项 zh-CN
-- ------------------------------------------------------------
INSERT INTO exam_question_option (question_id, lang_code, option_key, option_text, is_correct, sort) VALUES
-- Q1 出发地
(1, 'zh-CN', 'A', '江西瑞金', 1, 1),
(1, 'zh-CN', 'B', '贵州遵义', 0, 2),
(1, 'zh-CN', 'C', '陕西延安', 0, 3),
(1, 'zh-CN', 'D', '甘肃会宁', 0, 4),
-- Q2 长征结束标志
(2, 'zh-CN', 'A', '吴起镇会师', 0, 1),
(2, 'zh-CN', 'B', '会宁会师', 1, 2),
(2, 'zh-CN', 'C', '遵义会议召开', 0, 3),
(2, 'zh-CN', 'D', '四渡赤水', 0, 4),
-- Q3 判断
(3, 'zh-CN', 'A', '正确', 1, 1),
(3, 'zh-CN', 'B', '错误', 0, 2),
-- Q4 湘江后人数
(4, 'zh-CN', 'A', '约3万人', 1, 1),
(4, 'zh-CN', 'B', '约5万人', 0, 2),
(4, 'zh-CN', 'C', '约6万人', 0, 3),
(4, 'zh-CN', 'D', '约2万人', 0, 4),
-- Q5 判断
(5, 'zh-CN', 'A', '正确', 1, 1),
(5, 'zh-CN', 'B', '错误', 0, 2),
-- Q6 乌江后攻占
(6, 'zh-CN', 'A', '贵阳', 0, 1),
(6, 'zh-CN', 'B', '遵义', 1, 2),
(6, 'zh-CN', 'C', '昆明', 0, 3),
(6, 'zh-CN', 'D', '成都', 0, 4),
-- Q7 判断
(7, 'zh-CN', 'A', '正确', 1, 1),
(7, 'zh-CN', 'B', '错误', 0, 2),
-- Q8 四渡赤水省份
(8, 'zh-CN', 'A', '川黔滇交界', 1, 1),
(8, 'zh-CN', 'B', '湘赣交界', 0, 2),
(8, 'zh-CN', 'C', '陕甘交界', 0, 3),
(8, 'zh-CN', 'D', '鄂豫交界', 0, 4),
-- Q9 指挥者
(9, 'zh-CN', 'A', '毛泽东', 1, 1),
(9, 'zh-CN', 'B', '蒋介石', 0, 2),
(9, 'zh-CN', 'C', '张国焘', 0, 3),
(9, 'zh-CN', 'D', '王明', 0, 4),
-- Q10 判断
(10, 'zh-CN', 'A', '正确', 1, 1),
(10, 'zh-CN', 'B', '错误', 0, 2),
-- Q11 娄山关诗句
(11, 'zh-CN', 'A', '而今迈步从头越', 1, 1),
(11, 'zh-CN', 'B', '苍山如海', 0, 2),
(11, 'zh-CN', 'C', '残阳如血', 0, 3),
(11, 'zh-CN', 'D', '马蹄声碎', 0, 4),
-- Q12 判断
(12, 'zh-CN', 'A', '正确', 1, 1),
(12, 'zh-CN', 'B', '错误', 0, 2),
-- Q13 金沙江后摆脱
(13, 'zh-CN', 'A', '数十万国民党军', 1, 1),
(13, 'zh-CN', 'B', '日本侵略军', 0, 2),
(13, 'zh-CN', 'C', '地方民团', 0, 3),
(13, 'zh-CN', 'D', '湘军', 0, 4),
-- Q14 判断
(14, 'zh-CN', 'A', '正确', 1, 1),
(14, 'zh-CN', 'B', '错误', 0, 2),
-- Q15 泸定桥
(15, 'zh-CN', 'A', '铁索桥', 1, 1),
(15, 'zh-CN', 'B', '浮桥', 0, 2),
(15, 'zh-CN', 'C', '木船', 0, 3),
(15, 'zh-CN', 'D', '索道', 0, 4),
-- Q16 判断
(16, 'zh-CN', 'A', '正确', 1, 1),
(16, 'zh-CN', 'B', '错误', 0, 2),
-- Q17 腊子口后
(17, 'zh-CN', 'A', '甘南', 1, 1),
(17, 'zh-CN', 'B', '陕北', 0, 2),
(17, 'zh-CN', 'C', '川北', 0, 3),
(17, 'zh-CN', 'D', '黔西', 0, 4),
-- Q18 判断
(18, 'zh-CN', 'A', '正确', 1, 1),
(18, 'zh-CN', 'B', '错误', 0, 2),
-- Q19 遵义会议后领导
(19, 'zh-CN', 'A', '毛泽东', 1, 1),
(19, 'zh-CN', 'B', '王明', 0, 2),
(19, 'zh-CN', 'C', '博古', 0, 3),
(19, 'zh-CN', 'D', '李德', 0, 4),
-- Q20 先遣队司令
(20, 'zh-CN', 'A', '刘伯承', 1, 1),
(20, 'zh-CN', 'B', '彭德怀', 0, 2),
(20, 'zh-CN', 'C', '林彪', 0, 3),
(20, 'zh-CN', 'D', '贺龙', 0, 4);

-- ------------------------------------------------------------
-- 5. 选项 en-US
-- ------------------------------------------------------------
INSERT INTO exam_question_option (question_id, lang_code, option_key, option_text, is_correct, sort) VALUES
(1, 'en-US', 'A', 'Ruijin, Jiangxi', 1, 1),
(1, 'en-US', 'B', 'Zunyi, Guizhou', 0, 2),
(1, 'en-US', 'C', "Yan'an, Shaanxi", 0, 3),
(1, 'en-US', 'D', 'Huining, Gansu', 0, 4),
(2, 'en-US', 'A', 'Rendezvous at Wuqizhen', 0, 1),
(2, 'en-US', 'B', 'Rendezvous at Huining', 1, 2),
(2, 'en-US', 'C', 'The Zunyi Conference', 0, 3),
(2, 'en-US', 'D', 'The Chishui crossings', 0, 4),
(3, 'en-US', 'A', 'True', 1, 1),
(3, 'en-US', 'B', 'False', 0, 2),
(4, 'en-US', 'A', 'About 30,000', 1, 1),
(4, 'en-US', 'B', 'About 50,000', 0, 2),
(4, 'en-US', 'C', 'About 60,000', 0, 3),
(4, 'en-US', 'D', 'About 20,000', 0, 4),
(5, 'en-US', 'A', 'True', 1, 1),
(5, 'en-US', 'B', 'False', 0, 2),
(6, 'en-US', 'A', 'Guiyang', 0, 1),
(6, 'en-US', 'B', 'Zunyi', 1, 2),
(6, 'en-US', 'C', 'Kunming', 0, 3),
(6, 'en-US', 'D', 'Chengdu', 0, 4),
(7, 'en-US', 'A', 'True', 1, 1),
(7, 'en-US', 'B', 'False', 0, 2),
(8, 'en-US', 'A', 'Sichuan-Guizhou-Yunnan border', 1, 1),
(8, 'en-US', 'B', 'Hunan-Jiangxi border', 0, 2),
(8, 'en-US', 'C', 'Shaanxi-Gansu border', 0, 3),
(8, 'en-US', 'D', 'Hubei-Henan border', 0, 4),
(9, 'en-US', 'A', 'Mao Zedong', 1, 1),
(9, 'en-US', 'B', 'Chiang Kai-shek', 0, 2),
(9, 'en-US', 'C', 'Zhang Guotao', 0, 3),
(9, 'en-US', 'D', 'Wang Ming', 0, 4),
(10, 'en-US', 'A', 'True', 1, 1),
(10, 'en-US', 'B', 'False', 0, 2),
(11, 'en-US', 'A', 'Now we stride forward anew', 1, 1),
(11, 'en-US', 'B', 'Mountains like a sea', 0, 2),
(11, 'en-US', 'C', 'The setting sun like blood', 0, 3),
(11, 'en-US', 'D', 'Hooves in tatters', 0, 4),
(12, 'en-US', 'A', 'True', 1, 1),
(12, 'en-US', 'B', 'False', 0, 2),
(13, 'en-US', 'A', 'Tens of thousands of KMT troops', 1, 1),
(13, 'en-US', 'B', 'Japanese invaders', 0, 2),
(13, 'en-US', 'C', 'Local militia', 0, 3),
(13, 'en-US', 'D', 'Hunan forces', 0, 4),
(14, 'en-US', 'A', 'True', 1, 1),
(14, 'en-US', 'B', 'False', 0, 2),
(15, 'en-US', 'A', 'An iron-chain bridge', 1, 1),
(15, 'en-US', 'B', 'A pontoon bridge', 0, 2),
(15, 'en-US', 'C', 'Wooden boats', 0, 3),
(15, 'en-US', 'D', 'A ropeway', 0, 4),
(16, 'en-US', 'A', 'True', 1, 1),
(16, 'en-US', 'B', 'False', 0, 2),
(17, 'en-US', 'A', 'Southern Gansu', 1, 1),
(17, 'en-US', 'B', 'Northern Shaanxi', 0, 2),
(17, 'en-US', 'C', 'Northern Sichuan', 0, 3),
(17, 'en-US', 'D', 'Western Guizhou', 0, 4),
(18, 'en-US', 'A', 'True', 1, 1),
(18, 'en-US', 'B', 'False', 0, 2),
(19, 'en-US', 'A', 'Mao Zedong', 1, 1),
(19, 'en-US', 'B', 'Wang Ming', 0, 2),
(19, 'en-US', 'C', 'Bo Gu', 0, 3),
(19, 'en-US', 'D', 'Otto Braun', 0, 4),
(20, 'en-US', 'A', 'Liu Bocheng', 1, 1),
(20, 'en-US', 'B', 'Peng Dehuai', 0, 2),
(20, 'en-US', 'C', 'Lin Biao', 0, 3),
(20, 'en-US', 'D', 'He Long', 0, 4);

-- ============================================================
-- 题库完成：20 题（14 单选 + 6 判断），双语，全部已审核。
-- ============================================================
