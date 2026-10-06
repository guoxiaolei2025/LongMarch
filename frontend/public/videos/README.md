# videos/ —— 影视片段目录（*.mp4 不随仓库分发）

本目录存放战役相关的影视/纪录片片段，前端通过 `resource_asset.asset_url`
（`sql/migration_v2.sql` 中的种子数据）按以下路径引用：

| 文件 | 说明 | 配套字幕 |
|---|---|---|
| `xiangjiang.mp4` | 湘江战役片段 | `/subtitles/xiangjiang.{zh,en}.vtt` |
| `chishui.mp4` | 四渡赤水片段 | `/subtitles/chishui.{zh,en}.vtt` |
| `loushanguan.mp4` | 娄山关战斗片段 | `/subtitles/loushanguan.{zh,en}.vtt` |
| `ludingqiao.mp4` | 飞夺泸定桥片段 | `/subtitles/ludingqiao.{zh,en}.vtt` |

## 为什么没有 mp4 文件

仓库中原有的 4 个 mp4 为**占位片段**，其来源与授权未确认；
纪录片与影视资料的著作权通常归制片方所有，**不得随仓库公开分发**，
因此 `*.mp4` 已加入 `.gitignore`，不随仓库分发。
字幕文件为本项目自撰（CC BY-SA 4.0），**保留在** `../subtitles/` 中。

## 部署方如何填充

把已获授权（自有拍摄、公版资料、或已取得书面许可）的视频按上表文件名放入本目录即可，
无需改代码。缺少视频时详情页与播放器会显示为空，不影响其余功能；
也可通过后台 A06「素材管理」上传并替换 `resource_asset` 中的地址。

详见 `../../docs/素材版权说明.md`。
