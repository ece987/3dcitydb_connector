# 3DCityDB Connector
This application is developed as a 3D authoring tool for 3DCityDB using Blender Software interface. It is aimed for citydb admins/developers to connect city database and apply geometrical modifications to features, such as creating a new geometry, updating or deleting an existing one.
Although the semantic modification is partially possible, the application mainly developed to apply and write back the geometry changes to the database.

## CORE
Main working principle is a simple client-server communication. The backend file developed to serve the bridge between the database and the client(Blender). FastAPI is used as a framework.
<img src="assets/images/workflow2.png" width="900" height="240"> 

## HOW TO INSTALL
To be able to use this extenstion, the Blender software must be installed and open.
1. Download the ZIP file from GitHub.
2. Launch it inside the Blender add-on environment
    ***Edit -> Preferences -> Add-ons -> Install from disk***

    <img src="assets/images/image-1.png" width="700" height="400"> 

3. After a succesfull installation, press Ctrl+N to see the application panel. If you don't see it, please re-start Blender.

## RUN THE BACKEND (DOCKER)
**Prerequisites:** a 3DCityDB (PostgreSQL) instance must already be running and reachable — the backend image only contains the API, not the database itself.

1. Create a `.env` file with your database connection string:
    ```
    db_url=postgresql://user:pass@host:5432/citydb
    ```
    Note: if your citydb runs on your own machine (not in Docker), use `host.docker.internal` instead of `localhost`.

### Option A: Build from source
2. Build and run the container:
    ```
    cd backend
    docker build -t citydb-backend .
    docker run --env-file .env -p 8000:8000 citydb-backend
    ```

### Option B: Pull the pre-built image
The image is hosted privately on GitHub Container Registry. If you've been granted access:
2. Log in with a GitHub Personal Access Token (`read:packages` scope):
    ```
    docker login ghcr.io -u <your-github-username>
    ```
3. Pull and run:
    ```
    docker pull ghcr.io/ece987/3dcitydb-backend:latest
    docker run --env-file .env -p 8000:8000 ghcr.io/ece987/3dcitydb-backend:latest
    ```

Either way, the API is now available at `http://localhost:8000`.

## HOW TO USE
There are 2 ways to run this application:
1. Local server: If the citydb is located on your local machine (via Docker), the "http://localhost:8000" should be entered as the server URL.
2. Hosted server: If you connect to a public/private shared database, you can run API server in the docker container and connect to the DB server.

## GET 
1. Enter Server URL
2. Specifiy which collection to work with
3. Enter the objectid of the feature and fetch it to the scene.


<img src="assets/images/image-2.png" width="300" height="550"> 


The application currently supports GET operations only. But POST methods will be enabled and ready to use soon.

