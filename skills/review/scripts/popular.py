"""Names of packages that many projects use, to notice one that is almost such a name. Nobody is asked over the network.

In the last line of each list stand those that are almost the name of another one in it, and are well known themselves."""

import re

NODE = set("""react react-dom preact redux react-redux react-router react-router-dom next nuxt vue vuex pinia svelte angular express koa fastify hapi nest lodash lodash-es underscore ramda axios node-fetch
cross-fetch undici superagent request got chalk colors kleur picocolors commander yargs minimist inquirer prompts enquirer moment dayjs date-fns luxon typescript ts-node tsx esbuild rollup webpack webpack-cli vite vitest parcel
babel-core babel-loader eslint prettier jest mocha chai sinon ava cypress playwright puppeteer jsdom cheerio typeorm prisma mongoose mongodb mysql mysql2 sequelize knex redis ioredis sqlite3 better-sqlite3
dotenv cross-env rimraf mkdirp glob minimatch chokidar nodemon concurrently husky lint-staged uuid nanoid shortid bcrypt bcryptjs jsonwebtoken passport passport-local helmet cors body-parser cookie-parser express-session
multer morgan winston pino bunyan debug validator joi ajv class-validator formik react-hook-form styled-components classnames tailwindcss postcss autoprefixer sass node-sass bootstrap jquery three chart.js recharts
socket.io socket.io-client graphql apollo-server apollo-client rxjs zustand mobx immer swr async bluebird through2 semver execa shelljs fs-extra archiver sharp jimp nodemailer stripe twilio firebase firebase-admin
aws-sdk openai langchain handlebars mustache marked markdown-it highlight.js prismjs framer-motion storybook lerna turbo discord.js telegraf electron zod hono lru-cache qs form-data mime-types compression serve-static event-stream
color colord echarts jsdoc mssql preact-router prompt scrypt sqlite telegram through tslint""".split())
PYTHON = set("""requests urllib3 certifi idna charset-normalizer chardet httpx aiohttp httpcore flask django fastapi starlette uvicorn gunicorn werkzeug jinja2 markupsafe click typer rich tqdm colorama pydantic pydantic-core
pydantic-settings numpy pandas scipy matplotlib seaborn plotly scikit-learn scikit-image tensorflow keras torch torchvision transformers tokenizers datasets huggingface-hub accelerate sentence-transformers openai anthropic langchain tiktoken
sqlalchemy alembic psycopg2 psycopg2-binary psycopg asyncpg pymysql mysqlclient redis pymongo celery kombu boto3 botocore s3transfer awscli google-cloud-storage azure-storage-blob pytest pytest-cov pytest-asyncio pytest-mock coverage tox nox mypy
pyright ruff black isort flake8 pylint bandit pre-commit setuptools wheel twine virtualenv poetry pipenv python-dotenv python-dateutil pytz tzdata pyyaml toml tomli simplejson orjson ujson lxml beautifulsoup4 html5lib selenium playwright scrapy
pillow opencv-python cryptography pyjwt passlib bcrypt pyopenssl paramiko fabric ansible jsonschema attrs marshmallow djangorestframework django-cors-headers flask-cors flask-sqlalchemy flask-login websockets grpcio protobuf stripe twilio sentry-sdk
structlog loguru tenacity cachetools filelock packaging platformdirs psutil pyserial docker kubernetes jupyter notebook ipython ipykernel networkx sympy statsmodels xgboost lightgbm nltk spacy gensim pyarrow polars openpyxl xlsxwriter faker factory-boy hypothesis freezegun responses
cattrs cchardet dataset djongo pymssql scapy scrypt simpy torchx""".split())


def flat(name):
    return re.sub(r"[-_.]", "", name.lower())


def close(name, file):
    """The well known package that this name was probably meant to be: one letter more, less, other or swapped. Short names are too much alike to say."""
    known = NODE if file.endswith("package.json") or file == "npm" else PYTHON if re.search(r"requirements|pyproject|^pip$", file) else ()
    word = name.lower()
    if not known or word.startswith("@") or len(flat(word)) < 5 or word in known or file != "npm" and not file.endswith("package.json") and re.sub(r"[_.]", "-", word) in known:
        return ""
    return next((x for x in sorted(known) if len(x) >= 5 and near(word, x)), "")


def near(a, b):
    if flat(a) == flat(b):
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    left, right = a[at:], b[at:]
    return left[1:] == right[1:] or left[1:] == right or left == right[1:] or left[:2] == right[:2][::-1] and left[2:] == right[2:]
