# Base Images

这个仓库集中构建和发布基础镜像。工作流由 Actions 的 **Run workflow** 手动启动，发布后的运行摘要提供镜像地址和 digest。 [查看 Actions](https://github.com/RainLib/base-images/actions/workflows/base-images.yml)

## 添加镜像

在 `images/<镜像名>/` 放入 `Dockerfile` 和它需要的文件。目录名就是镜像名，构建上下文也使用该目录。选择 **All images** 时会自动发现新镜像。

本机需要 Python 3。新检出的仓库启用一次本地 Git 钩子。

```bash
git config --local core.hooksPath .githooks
```

暂存并提交 Dockerfile 的新增或删除时，钩子会根据本次提交中的镜像目录生成下拉选项，同步提交工作流。推送后，在 GitHub Actions 选择相应分支即可看到更新后的下拉。

- 省略 `image.json` 时构建 `linux/amd64`。需要 ARM64 时添加 `image.json`，内容为 `{"platform":"linux/arm64"}`。
- 可以在同一目录添加 `smoke.sh`。工作流会在构建后运行 `bash smoke.sh <本地镜像引用> <平台>`。脚本以退出码报告验证结果。

## 配置发布目标

默认使用 GitHub Actions 自带的 `GITHUB_TOKEN` 发布到 `ghcr.io/rainlib/<镜像名>`。GHCR 的首次发布为私有包，需要公开拉取时可在包的设置页调整可见性。 [GitHub Container registry 文档](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

GHCR 发布完成后，独立的 Runner 会用只读凭据按 tag 拉取镜像，核对 digest 和平台，并运行该镜像的试运行脚本。

发布到 Harbor 等 Registry 时，在仓库的 `Settings → Secrets and variables → Actions` 配置以下项目。

| 类型 | 名称 | 值 |
| --- | --- | --- |
| Variable | `BASE_IMAGE_REGISTRY` | Registry 主机名和可选端口，例如 `registry.example.com:8443` |
| Variable | `BASE_IMAGE_NAMESPACE` | 镜像项目或命名空间，例如 `base-img` |
| Secret | `REGISTRY_USERNAME` | 具有项目推送权限的账号 |
| Secret | `REGISTRY_PASSWORD` | 账号密码或机器人 token |

GitHub 托管 Runner 需要能访问目标 Registry 的 HTTPS 入口。仅内网可达的 Harbor 可以在内网机器从 GHCR 拉取镜像，再推送到 Harbor。

## 手动构建与发布

在 **Actions → Base images → Run workflow** 打开表单。

- **构建验证** 选择 **All images** 或一个镜像，版本留空。
- **发布** 选择 `main` 和一个镜像，填写版本号，例如 `1.21.1`。工作流会构建并发布所选镜像，GHCR 发布后会验证远端拉取。

## 脱敏运行时镜像

`desensitize-runtime-base` 面向 `linux/amd64`，包含 JRE 21、LibreOffice、中文字体、OfficeCLI `v0.1.36` 和固定提交的 pdf2docx。OfficeCLI 使用可在 Ubuntu 24.04 运行的静态 musl 发布包。构建时校验 OfficeCLI 二进制摘要，并运行 pdf2docx 转换验证。容器试运行使用合成文档完成 DOCX → PDF → DOCX 转换。

```bash
docker buildx build --platform linux/amd64 --load \
  --tag local/desensitize-runtime-base:ci images/desensitize-runtime-base
bash images/desensitize-runtime-base/smoke.sh local/desensitize-runtime-base:ci linux/amd64
```
