# RE4R Hybrid 1024 · Beta 1

本分支基于 Dimcirui 的 RE-Mesh-Editor-BlendShape 0.75.2。新增 RE4R 单 Mesh 1,024 个加权骨骼槽位及配套蒙皮着色器导出。测试包不含模型、游戏文件或 Microsoft DXC。

## 群友试用

1. 先备份自己的工程，停用其他版本的 RE Mesh Editor。Blender 4.3.2 或 5.1.2 的偏好设置 → 插件 → 从磁盘安装，直接选安装 ZIP，启用名称带 RE4R Hybrid 1024 的版本。请勿同时启用两个版本。此测试版采用手动更新。
2. 正常导入 .mesh.221108797。保留源文件所在的 natives/STM 目录及同名 .mdf2.32 和它引用的 .mmtr.221007879。可以关闭材质预览。超过 256 个映射项时，导入器按本分支的混合格式读取，其他实验编码可能不兼容。
3. 复制原 Mod 到独立测试目录。在副本的相同 natives/STM 相对路径导出 Mesh。插件会替换目标 Mesh 和同名 MDF，并把需要的 MMTR 副本写进 _Chainsaw/MasterMaterial/Custom/H10。只重定向有扩展顶点的材质，未涉及的贴图、模板及物理数据仍依赖原 Mod。请保留完整目录。不要把测试结果直接覆盖母版。
4. 导出面板的 **源 MDF2.32** 默认先找目标旁的同名文件，再找导入源旁的同名文件。要换源请手动指定。**源 natives/STM** 指向可以找到模板的解包根目录。输出到目录结构外时，MDF 和 Mesh 并排，模板写入旁边的 natives/STM。
5. 首次转换新模板需要 Windows x64 的 [Microsoft DirectX Shader Compiler](https://github.com/microsoft/DirectXShaderCompiler/releases)。解压官方 Windows 包，在 **DXC x64** 选含 dxcompiler.dll 与 dxil.dll 的 bin/x64 目录。也可设置 RE4_DXC_DIR，或使用已安装的 Vulkan SDK / Windows SDK。仅选可信目录。导入、普通导出、复用已验证的 Kuro K10 模板或本插件生成的 H10 模板无需 DXC。
6. 保持 Limit Total 关闭。若要复核 Kuro 一对一顶点数，关闭 Split Loop Vertices、Preserve Sharp Edges 和 Auto Solve Repeated UVs。常规制作可保留拆点以维护 UV、切线和硬边。系统控制台显示加权数量、扩展顶点数及材质名。请反馈 Blender 版本、控制台报错和实际游戏表现。

## 适用范围

- 1,024 是单个网格共享表的容量，编号 0 到 1023。普通顶点最多 8 个影响。扩展顶点最多 6 个影响，每个索引 10 位，权重仍为 8 位。两个小端 32 位字各用高两位 11 作联合标记。若 7 或 8 影响的顶点合计需要超过 256 根骨骼，导出将停止。保留上游的 0.002 权重阈值。数量与物理节点数无直接对应关系。
- 支持已识别的 RE4 SDF / DXIL Skinning VS、CS 结构。检查反射、接口及校验值，保留像素着色器，遇到不支持的模板停止。未承诺所有材质、阴影、LOD、其他渲染插件兼容。不会制作 Chain、GPuC 或自动转换游戏的物理文件。重新独立导出 MDF 可能覆盖 H10 引用，请最后再导出 Mesh。
- 基准为 Kuro 身体 LOD0。47,162 顶点中有 7,030 个扩展顶点，341 个保留七或八影响。验证覆盖 Blender 往返及两份模板与既有测试版本的哈希比对。此次导出的新文件尚待游戏实测。
- 源码回归可用 Python + NumPy 运行 python tests/test_re4_hybrid.py 和 python tests/test_meshfix_weight_codec.py。DXIL 读写与哈希函数部分改编自 MK 的 MMTR-Workbench，许可见 modules/mesh/hybrid_mmtr/LICENSE.txt。
