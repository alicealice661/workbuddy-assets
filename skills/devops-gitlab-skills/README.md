# GitLab DevOps Skill

用命令行直接操作 GitLab：查项目、建 issue、开/合并 MR、查看与触发 CI/CD 流水线。兼容 GitLab.com 与私有化部署 9.0+，自带开箱即用的 Python CLI。

## 能做什么

子命令：`list-projects / get-project / list-issues / create-issue / list-mrs / create-mr / merge-mr / list-pipelines / trigger-pipeline`

## 前置条件

- Python 3.8+，且已安装 `requests`（`pip install requests`）
- 目标服务的地址与凭据，通过环境变量（`GITLAB_URL / GITLAB_TOKEN`）或 `~/.devops-skills/gitlab.json` 提供

**凭据只走环境变量或配置文件，不要写在命令行参数里。**

## 用法

```bash
python scripts/gitlab_cli.py --help
```

全部子命令与参数见 `SKILL.md` 与 `references/USAGE.md`。

## 安全

- 查询类命令可直接使用；写操作执行前请确认目标对象。
- 删除类操作不可恢复，务必先核对 id 并二次确认。

## 联系与支持

📧 77890866@qq.com　|　🌐 https://www.restartx.top

源码：https://github.com/weiguang1017/gitlab-devops-skill
