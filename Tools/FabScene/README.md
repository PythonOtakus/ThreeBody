# Tools/FabScene · A–B 场景视觉叠加工具（UE 5.9 Python）

用于在**不改关卡原件、不改 Source/Config、不改玩法碰撞**的前提下，把 Fab 目标素材
（`[FREE] Mountain Tops for Unreal Engine 5+`、`Perfect Fire VFX`）与项目内**真实已落地**
材质/网格，以可重复、可撤回的临时视觉 Actor 方式接入运行时生成的 A–B 地图。

> 完整实测事实、坐标推导、预算与边界见 `docs/UE5/FAB_SCENE.md`。
> 截至清单生成时：两个 Fab 目标包在本机 **0 个真实文件**（仅目录缓存条目）；
> 工具已可运行，并会在目标包可用时自动发现；当前优先使用真实已落地的
> `M_ChaogeTerrain_PBR` + 引擎 `BasicShapes` 做岩组回退，营火只做准备、不伪造特效。

## 文件

| 文件 | 用途 |
|---|---|
| `fab_scene_manifest.json` | 机器可读清单：目标包元数据/发现规则、已落地资产、4 个 A–B 岩组锚点、B 营火锚点、染色档位、4GB 预算、安全边界 |
| `fab_scene_inventory.json` | `scan_fab_scene.py --write` 生成的本机真实扫描快照（含大小/哈希/状态） |
| `scan_fab_scene.py` | 离线只读扫描：工程 Content、Stage/Fab、VaultCache（只读 SQLite 计数）、Epic 清单、引擎内置资源、运行时地图证据 |
| `verify_fab_scene.py` | 离线验证：语法/导入白名单、UE 脚本 AST 安全策略、清单/实时扫描一致性、锚点净空、预算、纯逻辑单测 |
| `fab_scene_core.py` | 离线/UE 共用纯逻辑：地形采样、确定性岩组摆放、候选筛选、预算与状态路径校验 |
| `fab_scene_ue.py` | UE 编辑器内 Python 工具：`status / probe / apply / rollback`（只在 PIE 游戏世界生成临时 Actor） |
| `mock_ue_selftest.py` | 离线 mock 干跑：在系统临时目录用假 `unreal` 模块执行 `probe/apply/status/rollback` 全流程，结束自动清理 |

## 离线命令（不启动 UE）

```powershell
# 打印真实核验摘要（只读，不写文件）
python -B Tools\FabScene\scan_fab_scene.py

# 刷新本机扫描快照
python -B Tools\FabScene\scan_fab_scene.py --write

# 离线验证（语法、安全策略、清单、锚点、预算、扫描快照、单测）
python -B Tools\FabScene\verify_fab_scene.py

# UE 脚本逻辑 mock 干跑（只在系统临时目录操作）
python -B Tools\FabScene\mock_ue_selftest.py
```

## 在常驻 UE 编辑器内运行（需先手动启动/确认 PIE）

推荐通过官方本机 MCP 的 `execute_python` 或编辑器 Python 执行：

```python
import runpy
m = runpy.run_path(r"E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py", run_name="fab_scene_ue")
print(m["run_command"]("status"))     # 只读：PIE 状态 / 已生成管理 Actor / 状态文件摘要
print(m["run_command"]("probe"))      # 只读：AssetRegistry 发现目标包候选与已落地资产可加载性
print(m["run_command"]("apply"))      # 需 PIE：幂等生成 A–B 24 块岩组 + 营火叠加（若目标包可用）
print(m["run_command"]("rollback"))   # 撤回：销毁本工具标签的全部临时 Actor 并清状态
```

命令行形式（在编辑器 Python 环境中）：

```text
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command status
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command probe
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command apply --campfire-state auto
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command apply --campfire-state lit
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command rollback
```

可选显式覆盖（目标包已安装但想指定具体资产时）：

```python
m["run_command"]("apply", rock_mesh=["/Game/.../SM_xxx"], fire_system="/Game/.../NS_xxx", campfire_state="lit")
```

## 行为与安全

- **PIE-only**：通过 `UnrealEditorSubsystem.get_game_world()` 取得运行时世界；无 PIE 时 `apply` 直接拒绝，不触碰编辑器世界或 `/Engine/Maps/Entry`。
- **只临时生成**：所有 Actor/材质实例均为运行期临时对象，不调用任何保存资产/关卡 API；PIE 结束自动销毁，状态仅写 `Saved/FabScene/fab_scene_state.json`。
- **无玩法碰撞**：所有叠加 Actor `SetActorEnableCollision(False)`、组件 `NO_COLLISION`、关闭重叠事件/贴花/投影。
- **幂等/可撤回**：全部 Actor 带 `FabSceneManaged_v1` 标签；`apply` 先清旧再生成，失败时清理本次已生成物；`rollback` 只销毁带此标签的 Actor。
- **目标包缺失不造假**：`Perfect Fire VFX` 无真实文件时，B 营火返回 `prepared_only_missing_target_package`，不生成替代特效；现有 `M_ChaogeFlame/M_ChaogeSmoke` 运行时表现保持不动。
- **4GB 预算**：24 岩块实例 / 最多 2 个网格（单网格 ≤12,000 三角）/ 最多 1 个火 Niagara 系统 / 0 新增贴图 / 无投影 / 无碰撞；优先给外部网格套用已落地 PBR MID，避免额外 4K 贴图驻留。
- **未做**：未启动 UE、未编译、未联网、未读取凭据、未付费/上传/提交、未改 `Source/`、`Config/`、`Content/`、`Stage/` 或其它会话目录。
