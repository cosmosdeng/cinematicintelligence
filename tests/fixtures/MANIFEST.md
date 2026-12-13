# 测试素材与实验产物清单（CI-FIX-001）

-   记录者：MimoCode
-   日期：2026-12-11
-   依据：TECHNICAL_DECISIONS.md D-02（用户批准）
-   来源：原存放于 `/tmp/`（易失），按 D-02 归档至 `tests/fixtures/` 与
    `tests/evaluation/`。

## 归档原则

-   大体积媒体（`*.mov` 等）**不**提交进 Git，仅保留在工作区；
    本清单登记路径、大小与 SHA-256 以便校验。
-   图片帧（`*.jpg`）为真实媒体派生素材，同样不提交进 Git，仅登记。
-   文本类模型输出（`*.txt`）与本清单提交进 Git。

## fixtures/（源素材）

| 路径 | 大小 | SHA-256 | 来源 |
| --- | --- | --- | --- |
| `fixtures/media/test.mov` | 147114245 | `dc2e0866c71f1100bf6d735a6d03ef8cf659e3e4a4a1218c8ff0ff3e5574d0a3` | 原 `/tmp/test.mov`，64s 1080p24 测试视频 |

## evaluation/wemm-static/（静态图片推理，TEST 前身）

原 `/tmp/wemm-frame-0*.jpg`、`/tmp/wemm-contact-sheet.jpg`（2026-12-11）。

| 路径 | 大小 | SHA-256 |
| --- | --- | --- |
| `evaluation/wemm-static/wemm-frame-01.jpg` | 3069 | `0870ed973ebddd61c12743522a46478f7087600e7740478f9d4188f11a94d287` |
| `evaluation/wemm-static/wemm-frame-02.jpg` | 4187 | `4eed8c35c41157849f77515fbfac1171240b33ef915138f76a23047d952d72c1` |
| `evaluation/wemm-static/wemm-frame-03.jpg` | 3699 | `4a9e0a75bce089a429f10c5279c132c27284cab07c383547ad5ebdc5d220f283` |
| `evaluation/wemm-static/wemm-frame-04.jpg` | 3653 | `7d37d6d3e9c801ad334c364d09dbadf26f371ef7b6c9f6403fd1973d7592681c` |
| `evaluation/wemm-static/wemm-contact-sheet.jpg` | 63840 | `2e5eeb8b887b6afe1ad3d1c95046edd452e2ea85cef3e05f5262b0e9129aa8f2` |

## evaluation/wemm-test/（原生视频-音频联合推理）

原 `/tmp/wemm-test/`。`frame-32.txt`、`frame-45.txt` 为模型文本输出（入库 Git）。

| 路径 | 大小 | SHA-256 |
| --- | --- | --- |
| `evaluation/wemm-test/frame-1.jpg` | 358428 | `1233a4796f0062fec42bf8c6c7654f2ef25db50f4daf3f2f557ba788f81f6eb1` |
| `evaluation/wemm-test/frame-2.jpg` | 84253 | `ad3835dab9efe5cdc60f528fabe5e8de7805bb97f4e6474729e9cd3ae5c1a6c1` |
| `evaluation/wemm-test/frame-3.jpg` | 190103 | `de2eed98cffb103d0c70ed9395b32383fdc417e04b9507ae0b7c2573d8a4d478` |
| `evaluation/wemm-test/frame-4.jpg` | 179020 | `091c0ae5cb53aed3ee2593e35292d0473e3ae9050cbfe961f16ffec242e45e4e` |
| `evaluation/wemm-test/frame-5.jpg` | 145115 | `76b1c53efa020ee459a70797704893c90b98e9384b9ec2f7792bbb2c9c010283` |
| `evaluation/wemm-test/frame-32.jpg` | 190798 | `4efb5ee8a155960ae0f225a8479d7b5f15e49cd30db19a34289100c480372e56` |
| `evaluation/wemm-test/frame-45.jpg` | 179020 | `091c0ae5cb53aed3ee2593e35292d0473e3ae9050cbfe961f16ffec242e45e4e` |
| `evaluation/wemm-test/contact-sheet.jpg` | 208585 | `e975c07463a3748af094fe59577826e69f4c6d7b907180f49ab9b300af5c3961` |
| `evaluation/wemm-test/frame-32.txt` | 2313 | `77c5d741665673978ce43a5b5b411d287f783be7514c8c9d4a0044077ea9d443` |
| `evaluation/wemm-test/frame-45.txt` | 2222 | `eba52d2588dcce8d26352d9a21654949249e99557746d602d161fac4fb71f12a` |

注：`frame-4.jpg` 与 `frame-45.jpg` 内容相同（同 SHA-256），系当时抽帧
脚本时间点重复，予以保留原样。

## evaluation/wemm-ab-frames/（A/B 抽帧对比）

原 `/tmp/wemm-ab-frames/`。

| 路径 | 大小 | SHA-256 |
| --- | --- | --- |
| `evaluation/wemm-ab-frames/frame-5.jpg` | 4177 | `aa46ac35bc5157c701d87db3da92beba8f32ed998d131908840fb070d485b6e4` |
| `evaluation/wemm-ab-frames/frame-15.jpg` | 3677 | `29d20467070abdd8d0f461107522d705c7ccb478e79d3ca769871d14c699f12c` |
| `evaluation/wemm-ab-frames/frame-25.jpg` | 3845 | `3dc0b900938867f4e2168993d231509edea827e869b3fb0612658b8ecd411568` |
| `evaluation/wemm-ab-frames/frame-35.jpg` | 3892 | `f17e2d3a30ba5d1dc3cd485bb9c2debd0b15ff00fd437673d72353e3a0d9bb48` |
| `evaluation/wemm-ab-frames/frame-45.jpg` | 4245 | `19de601b20be85dae1c04bf10ed9ef991c59e598a5c6ef237c682f1cfd776106` |
| `evaluation/wemm-ab-frames/frame-55.jpg` | 4117 | `e29025b552e10eaacdf43567034ba165ec319ef5944457707a4bbe8f5b4a97db` |
| `evaluation/wemm-ab-frames/contact-sheet.jpg` | 127458 | `98dcbac8248d1df6ab30e5431f67f7273f4589136f7189052b29d1f7b134707d` |

## evaluation/wemm-ab-enhanced/（增强/放大帧）

原 `/tmp/wemm-ab-enhanced/`。

| 路径 | 大小 | SHA-256 |
| --- | --- | --- |
| `evaluation/wemm-ab-enhanced/frame-5-enhanced.jpg` | 66794 | `02654537be239d84604834f8c66a26518fcfc5b7ebf458fc70214804d8a00c84` |
| `evaluation/wemm-ab-enhanced/frame-5-upscaled.jpg` | 53245 | `12c7af9e2903e0d47a20ee004b1d0e4dff74b6a5aef67896d7154418f57bcfdc` |
| `evaluation/wemm-ab-enhanced/frame-25-enhanced.jpg` | 68544 | `bb7f96efe6ba6a7e024544f95100182f86bd2b55175e739d639cfb7dcb78266a` |
| `evaluation/wemm-ab-enhanced/frame-25-upscaled.jpg` | 53508 | `37d226414bfe90182f89a228c529ab75b00aaec0bbca8a44eb5988f20ded664f` |
| `evaluation/wemm-ab-enhanced/frame-45-enhanced.jpg` | 72601 | `ce11962797e6e19d21327783a54f658be844c73430adb7f33ac87a17ed8ef23c` |
| `evaluation/wemm-ab-enhanced/frame-45-upscaled.jpg` | 56391 | `19b11a863db9ccdb1cf2a36eadd6447386031f98f3c6439cbf18a2855b891731` |
| `evaluation/wemm-ab-enhanced/frame-55-enhanced.jpg` | 72070 | `193194d0d80801096ee22118425053c1337ee2c45814913612e9a0a5ca53f161` |
| `evaluation/wemm-ab-enhanced/frame-55-upscaled.jpg` | 55993 | `c0c276bb65e5fc031fb64914e18c886d54d9823448e6233b1c162ce625d7a3a5` |

## 校验方法

```bash
cd tests
sha256sum fixtures/media/test.mov
# 期望：dc2e0866c71f1100bf6d735a6d03ef8cf659e3e4a4a1218c8ff0ff3e5574d0a3
```

## fixtures/modality/（Sprint 4 模态隔离素材，2026-12-11 由 test.mov 派生）

生成命令：
`ffmpeg -i tests/fixtures/media/test.mov -vn -acodec pcm_s16le -ar 16000 -ac 1 tests/fixtures/modality/test_audio_only.wav`
`ffmpeg -i tests/fixtures/media/test.mov -c:v copy -an tests/fixtures/modality/test_video_only.mov`

| 路径 | 大小 | SHA-256 | 说明 |
| --- | --- | --- | --- |
| `fixtures/modality/test_audio_only.wav` | 2058744 | `e032630ecff5f0368b1952f84a974b74a31ee076592d2b38a47ed577067b21bd` | 16kHz 单声道纯音轨（TEST-A） |
| `fixtures/modality/test_video_only.mov` | 128586487 | `e222b2cbd4aca2da75e3642e3b496c31fdb38b735beaa7094d08d8a4c805f94d` | 无音轨视频副本（TEST-B） |

同为大体积媒体，不提交进 Git，仅登记。
