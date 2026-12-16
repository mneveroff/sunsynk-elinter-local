FROM python:3.14-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY custom_components/elinter_direct/LICENSE-solark.txt custom_components/elinter_direct/
COPY custom_components/elinter_direct/driver/ custom_components/elinter_direct/driver/
RUN pip install --no-cache-dir .
USER 1000:1000
ENTRYPOINT ["elinter"]
CMD ["--help"]
