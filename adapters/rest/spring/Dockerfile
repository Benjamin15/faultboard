FROM maven:3-eclipse-temurin-25 AS build
WORKDIR /src
COPY pom.xml .
COPY src ./src
RUN mvn -q -B package -DskipTests

FROM eclipse-temurin:25-jre
COPY --from=build /src/target/api.jar /api.jar
CMD ["java", "-jar", "/api.jar"]
