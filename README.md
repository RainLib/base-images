# Base Images

这个仓库集中构建和发布基础镜像。PR 和 `main` 分支运行构建验证，Actions 支持手动选择镜像。镜像版本 tag 触发构建、验证和发布，运行摘要提供镜像地址和 digest。 [查看 Actions](https://github.com/RainLib/base-images/actions/workflows/base-images.yml)

## 添加镜像

在 `images/<镜像名>/` 放入 `Dockerfile` 和它需要的文件。工作流自动发现该目录，目录名就是镜像名，构建上下文也使用该目录。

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

## 发布版本

在 `main` 上打 `<镜像名>/v<版本>` tag。下面的命令发布 `desensitize-runtime-base:1.21.0`，地址由上面的配置决定。

```bash
git switch main
git pull --ff-only
git tag desensitize-runtime-base/v1.21.0
git push origin refs/tags/desensitize-runtime-base/v1.21.0
```

## 脱敏运行时镜像

`desensitize-runtime-base` 面向 `linux/amd64`，包含 JRE 21、LibreOffice、中文字体、OfficeCLI `v0.1.36` 和固定提交的 pdf2docx。OfficeCLI 使用可在 Ubuntu 24.04 运行的静态 musl 发布包。构建时校验 OfficeCLI 二进制摘要，并运行 pdf2docx 转换验证。容器试运行使用合成文档完成 DOCX → PDF → DOCX 转换。

```bash
docker buildx build --platform linux/amd64 --load \
  --tag local/desensitize-runtime-base:ci images/desensitize-runtime-base
bash images/desensitize-runtime-base/smoke.sh local/desensitize-runtime-base:ci linux/amd64
```
