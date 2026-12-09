# CNB 云原生开发直进应用

仓库根目录的 `.cnb.yml` 使用 CNB **onlyPreview**（beta）模式：

- 拉取已推送的 `docker.cnb.cool/icy.com.zba/agent1:allinone`；
- 启动镜像内的 PostgreSQL、Alembic、FastAPI；
- 由 nginx 提供前端并代理 API；
- 监听 CNB 要求的 `8686`；
- 点击云原生开发后直接打开应用页面。

需要自行重建镜像时，使用 `Dockerfile.allinone`（见下文）。

## 预览账号

```text
owner@shipshape.local
DemoOnly-2026!
```

这是 onlyPreview 演示账号，仅用于预览环境。生产部署不要使用固定密码。

## 镜像单独运行

```bash
docker build -f Dockerfile.allinone -t shipshape-ai:allinone .
docker run --rm -p 8686:8686 \
  -e SHIPSHAPE_EMAIL=owner@example.com \
  -e SHIPSHAPE_PASSWORD='ChangeMe-123456' \
  shipshape-ai:allinone
```

打开 `http://127.0.0.1:8686/login`。

持久化数据：

```bash
docker run -d --name shipshape \
  -p 8686:8686 \
  -v shipshape-pg:/var/lib/postgresql \
  -v shipshape-projects:/data/projects \
  -v shipshape-workspaces:/data/workspaces \
  -e SHIPSHAPE_EMAIL=owner@example.com \
  -e SHIPSHAPE_PASSWORD='ChangeMe-123456' \
  shipshape-ai:allinone
```

## 注意

- onlyPreview 是 CNB beta；若平台未启用，会回落为普通开发环境。
- 镜像内置本地 PostgreSQL，适合预览和单机演示，不是高可用部署。
- 默认 `APP_ENV=development`；正式部署必须设置强 `AUTH_SECRET_KEY`、数据库密码和 HTTPS。
- 镜像不包含 `.env`、LLM Key 或历史数据。
