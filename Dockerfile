FROM eclipse-temurin:25-jre-noble@sha256:22979b66470fe2b26bfe2716793388ddcc131cc6965772f1d0383c8154138fdd
WORKDIR /app
COPY build/runtime/ ./
USER 65532:65532
ENTRYPOINT ["java", "-cp", "/app/*", "template.MainKt"]
