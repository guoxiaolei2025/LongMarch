-- ============================================================
-- 红军长征足迹数字展系统 战斗史料种子脚本
-- 内容：7 场核心战斗详情（battle + 中英双语 battle_lang）+ 关联诗词
-- 依据：《中国共产党简史》《红军长征史》等公开权威史料口径，人数为约数
-- 幂等：可重复执行（先清空战斗/诗词相关表再插入）
-- 前置：需先执行 init_schema.sql + seed_data.sql
-- ============================================================

USE long_march;

DELETE FROM long_march_poem;
DELETE FROM long_march_battle_lang;
DELETE FROM long_march_battle;

-- ------------------------------------------------------------
-- 1. 战斗主表（id 与 node_id 对应 2-8，便于记忆与关联）
-- ------------------------------------------------------------
INSERT INTO long_march_battle (id, node_id, enemy_troop_num, our_troop_num, enemy_equipment, our_equipment, battle_start_date, battle_end_date, enable) VALUES
(2, 2,
 '国民党军 30 万余人（湘江沿线第四道封锁线）',
 '中央红军 8.6 万余人（长征出发时），突破湘江后锐减至 3 万余人',
 '飞机、重炮、军舰协同，沿江构筑碉堡封锁线',
 '以步枪、机枪为主，弹药奇缺，携带大量笨重辎重',
 '1934-11-27', '1934-12-01', 1),
(3, 3,
 '黔军侯之担部 1 万余人据守江防',
 '中央红军先头部队及主力共 3 万余人',
 '凭借乌江天险设防，装备步枪、机枪',
 '步枪为主，无渡船，依靠竹筏、门板强渡',
 '1935-01-01', '1935-01-06', 1),
(4, 4,
 '国民党中央军及川、黔、滇军共 40 余万人围堵',
 '中央红军 3 万余人',
 '装备精良，有空军侦察轰炸与汽车运输',
 '步枪、机枪为主，弹药匮乏，机动靠双腿',
 '1935-01-19', '1935-03-22', 1),
(5, 5,
 '黔军王家烈部及中央军吴奇伟部，共 2 个师又 8 个团',
 '红一、红三军团等部 1 万余人',
 '中央军装备较好，有炮兵支援',
 '步枪、机枪为主，擅长山地穿插',
 '1935-02-24', '1935-02-28', 1),
(6, 6,
 '追剿之敌数十万人（滇军、中央军等）',
 '中央红军 3 万余人',
 '追兵有汽车与飞机，沿江设防',
 '仅靠皎平渡 7 只木船渡江',
 '1935-05-03', '1935-05-09', 1),
(7, 7,
 '守桥川军 2 个团',
 '红四团突击队千余人（其中突击勇士 22 名）',
 '占据铁索桥与桥头碉堡，火力封锁',
 '步枪、手榴弹、大刀，攀踏铁索强攻',
 '1935-05-29', '1935-05-29', 1),
(8, 8,
 '国民党新编第 14 师鲁大昌部 2 个营及增援',
 '红一军四团千余人',
 '凭腊子口天险筑碉堡、封锁隘口',
 '步枪、手榴弹，迂回攀岩夹击',
 '1935-09-16', '1935-09-17', 1);

-- ------------------------------------------------------------
-- 2. 战斗详情多语言（zh-CN）
-- ------------------------------------------------------------
INSERT INTO long_march_battle_lang (battle_id, lang_code, story_summary, battle_process, battle_significance) VALUES
(2, 'zh-CN',
 '中央红军长征途中突破国民党军第四道封锁线的最惨烈一战。11 月底，红军在广西全州、兴安一线的湘江两岸与优势敌军血战五昼夜，最终渡过湘江。',
 '1934 年 11 月 27 日，红一军团先头部队抢占湘江渡口，但中央纵队携带大量辎重行动迟缓，主力被阻于湘江两岸。国民党军 30 余万人从三面合围，在飞机、重炮掩护下发起进攻。红军将士浴血阻击，红五军团等部为掩护主力付出巨大牺牲，至 12 月 1 日中央机关和红军主力大部渡过湘江。',
 '突破湘江打破了国民党军将红军歼灭于湘江以东的企图，但红军由出发时的 8.6 万余人锐减至 3 万余人。惨重的损失使全军上下对错误军事路线的不满达到顶点，为遵义会议的召开创造了条件。'),
(3, 'zh-CN',
 '突破乌江天险之战。1935 年 1 月，中央红军在贵州瓮安江界河一带强渡乌江，打开了北进遵义的门户。',
 '1935 年 1 月 1 日，红一军团先头部队抵达乌江南岸，分三路在江界河、回龙场、茶山关强渡。红军以竹筏载突击队员，在火力掩护下冒着严寒抢渡，多次架桥失利后改以强渡加搭浮桥，击溃黔军侯之担部江防部队，主力于 1 月 6 日前后全部过江。',
 '突破乌江天险粉碎了敌人依托乌江设防的部署，使红军得以顺利进军黔北、占领遵义，为遵义会议的召开创造了有利条件。'),
(4, 'zh-CN',
 '毛泽东军事指挥的"得意之笔"。1935 年 1 月至 3 月，中央红军在川黔滇边区的赤水河畔往返机动四次渡河，在数十倍敌军围堵中跳出包围圈。',
 '一渡赤水：土城战斗失利后，红军西渡赤水河，进入川南。二渡赤水：红军杀回黔北，攻占娄山关、再取遵义，取得长征以来最大胜利。三渡赤水：红军佯装北渡长江，调动敌人。四渡赤水：红军突然南渡乌江，佯逼贵阳，威逼昆明，把几十万敌军甩在身后。',
 '四渡赤水是运动战的经典范例，充分展现了毛泽东机动灵活的指挥艺术，使中央红军完全摆脱了被动挨打的局面，为巧渡金沙江、跳出敌人包围圈创造了条件。'),
(5, 'zh-CN',
 '二渡赤水后红军回师黔北的关键之战。1935 年 2 月，红军攻克"一夫当关"的娄山关天险，取得遵义会议后第一个大胜仗。',
 '1935 年 2 月 24 日，红三军团向娄山关发起进攻，25 日夺占关口，26 日击溃黔军反扑。红军乘胜追击，直逼遵义，28 日再占遵义城，并击溃前来增援的中央军吴奇伟部，整个遵义战役共歼敌 2 个师又 8 个团。',
 '娄山关大捷是遵义会议确立毛泽东军事领导地位后取得的第一个重大胜利，有力证明了新的军事路线的正确，极大振奋了全军士气。战后毛泽东写下《忆秦娥·娄山关》。'),
(6, 'zh-CN',
 '红军跳出敌人包围圈的决定性一步。1935 年 5 月，中央红军在云南禄劝皎平渡仅靠 7 只木船，用 7 天 7 夜渡过金沙江，甩掉数十万追敌。',
 '红军佯攻昆明调动滇军回防，主力直插金沙江畔的皎平渡。5 月 3 日起，红军昼夜不停用 7 只木船分批渡江，至 5 月 9 日全部过江。等敌人追兵赶到江边时，红军已远走高飞。',
 '巧渡金沙江使中央红军摆脱了数十万国民党军的围追堵截，取得了战略转移中具有决定意义的胜利，掌握了长征的主动权。'),
(7, 'zh-CN',
 '红军长征中惊心动魄的一战。1935 年 5 月 29 日，红四团昼夜奔袭 240 里到达泸定桥，22 名勇士攀踏铁索飞夺泸定桥，粉碎了敌人让红军重蹈石达开覆辙的企图。',
 '5 月 28 日，红四团接令后一天一夜强行军 240 里，于 29 日晨赶到泸定桥西岸。下午 4 时发起总攻，22 名突击队员攀踏悬空的铁索，冒着对岸火力冲向桥东，后续部队铺板跟进，与东岸红军夹击，攻占桥头堡，随后占领泸定城。',
 '飞夺泸定桥使红军胜利渡过天险大渡河，彻底粉碎了蒋介石企图将红军消灭于大渡河以南、使之成为"石达开第二"的计划，打开了北上通道。'),
(8, 'zh-CN',
 '红军长征途中最后一道天险之战。1935 年 9 月，红一军四团突破腊子口隘口，打通了红军北上陕甘的通道。',
 '腊子口是岷山山脉中的一道隘口，两侧绝壁对峙，易守难攻。9 月 16 日红军发起进攻，正面受阻后，17 日晨红军战士攀上悬崖绝壁，迂回到敌人侧后，与正面强攻部队前后夹击，一举攻克腊子口。',
 '攻克腊子口打开了红军北上陕甘的大门，使中央红军得以顺利通过甘南藏区，向陕北进发，为长征的胜利结束创造了条件。');

-- ------------------------------------------------------------
-- 3. 战斗详情多语言（en-US）
-- ------------------------------------------------------------
INSERT INTO long_march_battle_lang (battle_id, lang_code, story_summary, battle_process, battle_significance) VALUES
(2, 'en-US',
 'The bloodiest battle of the Long March, breaking the enemy\'s fourth blockade line around the Xiang River in late November 1934.',
 'From November 27 to December 1, the Red Army fought five days and nights against over 300,000 KMT troops in the Xiang River area. Despite heavy losses, the main force and central organs crossed the river. The army shrank from over 86,000 to about 30,000 men.',
 'Breaking the Xiang River blockade paved the way for the Zunyi Conference, which corrected the erroneous military line.'),
(3, 'en-US',
 'Forcing the Wujiang River, a natural barrier in January 1935, opening the way to Zunyi.',
 'The vanguard units crossed the frozen river on bamboo rafts under fire, defeated the Guizhou provincial troops, and the main force crossed by January 6.',
 'The victory opened the road to Zunyi and created favorable conditions for the Zunyi Conference.'),
(4, 'en-US',
 'The "masterstroke" of Mao Zedong\'s military command - crossing the Chishui River four times to escape encirclement by hundreds of thousands of enemy troops.',
 'Between January and March 1935, the Red Army shuttled across the Chishui River four times, retaking Zunyi, feinting toward Guiyang and Kunming, and completely breaking out of the enemy encirclement.',
 'A classic example of mobile warfare that turned the strategic situation around for the Red Army.'),
(5, 'en-US',
 'Battle of Loushanguan, the first major victory after the Zunyi Conference, capturing the mountain pass on February 25-26, 1935.',
 'The Red 3rd Army Corps captured the pass and, following up, retook Zunyi and defeated the Central Army\'s Wu Qiwei division group, annihilating 2 divisions and 8 regiments in total.',
 'It proved the correctness of the new military line and inspired Mao\'s poem "Remembering Qin\'e: Loushanguan".'),
(6, 'en-US',
 'Crossing the Jinsha River: in early May 1935 the Red Army crossed on 7 boats in 7 days at Jiaopingdu, leaving hundreds of thousands of pursuers behind.',
 'After feinting toward Kunming, the Red Army rushed to Jiaopingdu ferry and crossed day and night from May 3 to 9. When the enemy arrived, the army was far away.',
 'A decisive victory in the strategic shift that gave the Red Army the initiative.'),
(7, 'en-US',
 'Capture of Luding Bridge on May 29, 1935: 22 warriors charged across the iron-chain bridge, breaking the natural barrier of the Dadu River.',
 'The Red 4th Regiment force-marched 120 km in one day and night, then 22 assault volunteers climbed the chains under enemy fire, seized the bridgehead and captured Luding town.',
 'The victory crushed the enemy\'s plan to annihilate the Red Army south of the Dadu River.'),
(8, 'en-US',
 'Battle of Lazikou Pass in mid-September 1935 - breaking the last major natural barrier and opening the road to northern Shaanxi.',
 'After a frontal attack stalled on September 16, troops climbed the cliffs to outflank the defenders and captured the pass on September 17.',
 'The breakthrough opened the gate to northern Shaanxi, paving the way for the end of the Long March.');

-- ------------------------------------------------------------
-- 4. 关联诗词（毛泽东，公开权威版本）
--    娄山关战斗专属词 + 长征全景诗（全局）
-- ------------------------------------------------------------
INSERT INTO long_march_poem (battle_id, lang_code, poem_title, poem_content, poem_note, audio_id, enable) VALUES
(5, 'zh-CN', '忆秦娥·娄山关',
 '西风烈，长空雁叫霜晨月。霜晨月，马蹄声碎，喇叭声咽。\n雄关漫道真如铁，而今迈步从头越。从头越，苍山如海，残阳如血。',
 '1935 年 2 月红军二渡赤水、再克娄山关后，毛泽东于战后所作，写景抒情、气势雄浑，末句"苍山如海，残阳如血"为千古名句。',
 NULL, 1),
(5, 'en-US', 'Remembering Qin\'e: Loushanguan',
 'Fierce the west wind,\nWild geese cry under the frosty morning moon.\nFrosty morning moon,\nHorses\' hoofs ring out,\nBugles sob low.\n\nLong is the road, iron are the passes;\nNow once more we cross their summit.\nOnce more we cross their summit:\nGreen hills like the sea,\nThe dying sun like blood.',
 'Written after the recapture of Loushanguan in February 1935, a bold lyric of the Long March.',
 NULL, 1),
(NULL, 'zh-CN', '七律·长征',
 '红军不怕远征难，万水千山只等闲。\n五岭逶迤腾细浪，乌蒙磅礴走泥丸。\n金沙水拍云崖暖，大渡桥横铁索寒。\n更喜岷山千里雪，三军过后尽开颜。',
 '毛泽东 1935 年 10 月红军到达陕北前夕所作，以雄浑笔触概括长征的艰险与胜利，是全篇总纲。',
 NULL, 1),
(NULL, 'en-US', 'The Long March',
 'The Red Army fears not the trials of the Long March,\nHolding light ten thousand crags and torrents.\nThe Five Ridges wind like gentle ripples,\nAnd the majestic Wumeng roll by, globules of clay.\nWarm the steep cliffs lapped by the Golden Sand\'s waves,\nCold the iron chains spanning the Dadu River.\nGlad the snow of Minshan\'s thousand li,\nAnd the three armies march on with shining faces.',
 'Written by Mao Zedong in October 1935 before the Red Army reached northern Shaanxi, summing up the trials and victory of the Long March.',
 NULL, 1);

-- ============================================================
-- 战斗史料填充完成：7 场战斗 + 14 条双语详情 + 4 条诗词（含英文版）。
-- ============================================================
