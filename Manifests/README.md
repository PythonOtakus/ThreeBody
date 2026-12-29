# 本地资产与校验

[SHA256.tsv](SHA256.tsv) 记录与本次代码配套的外部文件。每行依次为小写 SHA-256、十进制字节数、相对仓库根目录的路径，字段用制表符分隔，文件为 UTF-8、LF。散列覆盖文件原始字节。素材来源和用途另见 [Fab 记录](../ASSET_MANIFEST.json)。

## 恢复

从同版本的授权副本按原路径复制文件。清单不包含资源、下载凭据或下载服务。UE 工程先恢复 Content，网页恢复 Web，制作管线按需补齐 Stage，文档附图及视频在 docs。保留路径大小写，不要用文本工具重写资产。既有 Git 历史中的旧版素材不保证与本清单一致。

在仓库根目录使用 PowerShell 7，按需执行其中一行。

```powershell
./Tools/AssetInventory.ps1 -Scope Content
./Tools/AssetInventory.ps1 -Scope Web
./Tools/AssetInventory.ps1 -Scope Stage
./Tools/AssetInventory.ps1 -Scope docs
./Tools/AssetInventory.ps1
```

默认只读，逐项检查是否存在、字节数和 SHA-256。任何缺失或不匹配均报错，未列出的额外文件不影响校验。完整校验会读取约 44 GB。也可用 `Get-FileHash -Algorithm SHA256 -LiteralPath <文件路径>` 单独核对。

## 维护

- [根忽略规则](../.gitignore) 第一段排除机器缓存、构建输出、演练备份和私人参考资料。第二段从 Content、Stage、Web 和 docs 中分离 UE 资源包、Fab 样例、模型、影音、预览图集、网页内嵌素材与动作数据包。这些成套资产包括小文件。
- Git 不支持按大小自动忽略。新增独立文件达到 1 MiB 时，先将仓库相对路径加到根忽略规则末尾。清单本身例外。不要强制添加本地资产。
- 只有持有完整副本的维护者才应在资源写入结束后执行 `./Tools/AssetInventory.ps1 -Update`。更新使用 Git 的未跟踪文件清单和根忽略规则，不修改资源。旧条目缺失时中止。确认资源确实退役或改名后，先手动删除对应旧行并同步忽略规则，再更新。
- 提交前检查 `git diff -- Manifests/SHA256.tsv .gitignore`，同步保留配套的本地副本。清单能验证一致性，无法从散列恢复丢失的资产。
