# RE Mesh Editor · RE4R Hybrid 1024

**Beta 2.1**　·　Funnyguysmz 维护　·　Blender 4.3.2 / 5.1.2　·　Windows x64

让《生化危机 4 重制版》的单个 Mesh 最多使用 **1,024 根加权骨骼**。制作多层裙摆、袖套和外套时，可以给不同区域保留独立骨链。插件在导出时逐顶点选择编码，自动更新相关材质引用。

[中文操作指南](RE4R-Hybrid-1024.md) · [上游功能与英文文档](README.upstream.md) · [当前源码](https://github.com/Funnyguysmz/RE-Mesh-Editor-BlendShape/tree/main)

## 安装 Beta 2.1

当前源码包含头发和描边模板支持。旧版 Beta 2 安装包不含此更新。在本仓库根目录运行以下命令，使用当前提交生成安装包。

```sh
git archive --format=zip --prefix=RE-Mesh-Editor/ -o ../RE-Mesh-Editor-Hybrid.zip HEAD __init__.py addon_updater.py addon_updater_ops.py modules Presets LICENSE.GPL README.md README.upstream.md RE4R-Hybrid-1024.md
```

1. 备份旧插件和自定义预设，停用其他版本的 RE Mesh Editor。
2. 在 Blender 的 **编辑 → 偏好设置 → 插件 → 从磁盘安装** 中选择 ZIP，启用插件。
3. 确认插件名称含 **RE4R Hybrid 1024 beta 2.1**。版本号沿用上游 0.75.2。此版本手动更新，后续改动集中在 `main`。

## 从导入到交付

1. 复制完整 Mod，保留 `natives/STM` 下的 Mesh、同名 MDF 和所引用的 MMTR。只在副本上操作。
2. 导入 `.mesh.221108797`，正常编辑权重。关闭 **Limit Total**，避免提前裁掉有效影响。
3. 先完成材质编辑，最后导出 Mesh。首次转换新模板时，在 **DXC x64** 中指定 [Microsoft DXC](https://github.com/microsoft/DirectXShaderCompiler/releases) 的 `bin/x64` 目录。
4. 检查控制台中的加权骨骼数、扩展顶点数和材质名。把 Mesh、同名 `.mdf2.32` 和生成的 `_Chainsaw/MasterMaterial/Custom/H10` 模板一并交付，保留原有依赖。

## 哪些顶点能用扩展编码？

1,024 是整份 Mesh 共享的骨骼表容量。每个顶点能混合几根骨骼，取决于该顶点的编码和材质模板。

| 材质模板 | 普通顶点 | 需要扩展的顶点 |
| --- | --- | --- |
| 支持的八槽模板 | 最多 8 个影响 | 最多 6 个影响 |
| 已验证的四槽外套、头发及描边模板 | 最多 4 个影响，第 4 个有效索引须小于 192 | 最多 3 个影响 |

插件只重定向需要扩展的材质，保留像素着色器。遇到不支持的模板或权重布局会停止导出。请按报错定位材质和顶点，避免全局减权。CHAIN、JCNS 和 GPuC 仍需独立制作和验证。

## 身体与头发分开导出

每个 Mesh 单独计数。例如，夹克身体和头发可以各使用 1,024 项。多个 SubMesh 仍然共享所在 Mesh 的一张映射表。导出头发时，请同时检查发片、描边壳和透发层。对顶点顺序不同的描边壳，应按拓扑建立对应，再比较量化后的骨骼和权重。插件不会代替作者创建物理链。

## 验证范围

Kuro 1.5.1 身体 LOD0 的 449 和 1,024 两个版本均已在 Blender 4.3.2 与 5.1.2 完成导入、导出和回读。关闭拆点后，每组 47,162 个顶点的位置在容差内匹配，骨骼名和字节权重一致。头发实验样本的 28,336 个顶点在这两个 Blender 版本往返通过，覆盖 1,024 根加权骨和 12,700 个扩展顶点。新材质、其他 LOD、阴影和游戏内动态表现仍需单独验证。

反馈问题时请附 Blender 版本、材质名、影响数、复现步骤和控制台报错。请勿上传游戏资产。

## 来源与许可

本项目基于 [Dimcirui 的 BlendShape 分支](https://github.com/Dimcirui/RE-Mesh-Editor-BlendShape)，沿用其口型和基础法线处理。感谢 [NSA Cloud](https://github.com/NSACloud/RE-Mesh-Editor) 的原始编辑器和 [Ridog8](https://github.com/Ridog8/RE-Mesh-Editor-MeshFixes) 的 MeshFixes。

插件遵循 [GPL v3](LICENSE.GPL)。部分 DXIL 处理代码改编自 MK 的 MMTR-Workbench，详见[组件许可](modules/mesh/hybrid_mmtr/LICENSE.txt)。安装包不含模型、游戏资源或 DXC。
