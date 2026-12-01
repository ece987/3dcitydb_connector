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

3. After a succesfull installation, press N in the 3D view to see the application panel. If you don't see it, please re-start Blender.

## RUN THE BACKEND (DOCKER)
**Prerequisites:** a 3DCityDB (PostgreSQL) instance must already be running and reachable — the backend image only contains the API, not the database itself.

1. Create a `.env` file with your database connection string:
    ```
    db_url=postgresql://user:pass@host:5432/citydb
    ```
    Note: if your citydb runs on your own machine (not in Docker), use `host.docker.internal` instead of `localhost`.
    If the database CRS is 2D (e.g. EPSG:3946), also add its height system, e.g. `VERTICAL_SRID=5720`. For a 3D CRS, leave it out.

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

### Option C: Database and API together (Docker Compose)
Use this if you don't have a 3DCityDB yet. It needs no `db_url`; run it from the repository root.
1. Create a `.env` file next to `docker-compose.yml`. Set the CRS before the first start (defaults: 3946 and 5720, for Lyon):
    ```
    CITYDB_SRID=3946
    VERTICAL_SRID=5720
    ```
    For a 3D CRS, write `VERTICAL_SRID=` (empty). To change the default database password, add `POSTGRES_PASSWORD=...`.
2. Start the database and the API:
    ```
    docker compose up -d --build
    ```
3. Put your CityGML file in a `data` folder and import it:
    ```
    docker compose --profile tools run --rm citydb-tool import citygml /data/<file>.gml
    ```

Either way, the API is now available at `http://localhost:8000`.

## HOW TO USE
There are 2 ways to run this application:
1. Local server: If the citydb is located on your local machine (via Docker), the "http://localhost:8000" should be entered as the server URL.
2. Hosted server: If you connect to a public/private shared database, you can run API server in the docker container and connect to the DB server.

If the API runs on another computer, enter that computer's address as the server URL, e.g. `http://<server-ip>:8000`.

Click **Connect** after entering the server URL: the **Collection** dropdown then lists the collections of the database.

## GET 
1. Enter Server URL
2. Specifiy which collection to work with
3. Enter the objectid of the feature and fetch it to the scene.

**How it works:** Blender sends a `GET` request and the API answers with one JSON-FG document holding the feature's geometry in all its LODs, its attributes and its metadata. Blender builds one object per LOD and shows the most detailed one; use the **LOD** buttons to switch. Texture images are downloaded separately and placed on the faces. Each face keeps its polygon id from the database, which Update needs later.

<!-- TODO: READ image / gif -->


<img src="assets/images/add-on.png" width="300"> 

### Fetching an area
Leave the Feature field empty to fetch everything inside an area:
1. Click the selection button next to **BBox**. A map opens in your browser, zoomed to the data area of the collection (blue outline).
2. Drag a rectangle (scroll to zoom, hold Space and drag to move the map), click **Copy** and paste it into the **BBox** field.
3. Tick **All feature types** to get every standalone feature type in the area (buildings, bridges, terrain, ...), not only the selected collection.
4. Click **Fetch Feature**. The features appear at their real positions relative to each other.

There is no limit on the number of features: the size of the download depends on the area you pick.
**Recommended:** with textured data, keep the area to about **200 m × 200 m** (roughly 100 buildings). Measured on the Lyon dataset, 100 textured buildings are about 130 MB and take around 15 seconds. Untextured data is about 30 times smaller, so much larger areas are fine.


The application currently supports GET operations only. But POST methods will be enabled and ready to use soon.

**Update:** creating, updating, replacing and deleting features are now supported, as described below.

## CREATE, UPDATE, REPLACE, DELETE
These operations write directly to the database, so keep a backup. Select the mesh object first. **Confirm Geometry** and **Confirm Properties** run a quick check before you send; if you skip them, Create, Update and Replace show a warning.

### Create Feature
1. Choose the collection and type an id for the new feature in the Feature field.
2. Model or import a mesh and choose its **New LOD**. LOD 0 needs an open mesh, LOD 1 a closed one; LOD 2 and 3 accept both.
3. To place it on the map, click the globe button next to **New LOD**, click a spot near existing features, copy it and paste it into the **BBox** field. If you already fetched features and positioned the mesh next to them, skip this step.
4. Optional: in Edit Mode, select faces, choose a **Surface** (wall, roof, ...) and click **Tag Faces**. Tagged faces are stored as surface features.
5. Click **Create Feature**.

**How it works:** Blender sends the mesh as JSON-FG with a `POST` request. A closed mesh is stored as a Solid, an open one as a MultiSurface. The API adds the feature with its geometry, attributes and textures (JPEG or PNG). Connected faces with the same tag that lie in the same plane become one surface feature (e.g. a WallSurface) of the new feature. If the id already exists, nothing is written.

<!-- TODO: CREATE image / gif -->

### Update Feature
Fetch a feature, edit its mesh, textures or attributes and click **Update Feature**. Only the LOD of the selected object is changed. Before updating, make sure the Collection field shows the feature's own collection.

**How it works:** Blender sends the edited mesh with a `PATCH` request, together with the polygon ids of its faces. The API overwrites the stored geometry of this LOD in place, so polygons keep their ids and stay linked to their textures. Wall, roof and other surfaces that share these polygons are updated too. Other LODs stay as they are.

<!-- TODO: UPDATE image / gif -->

### Replace Feature
Replaces one LOD of a feature with the selected mesh. For a mesh that was not fetched, type the feature id in the Feature field and choose **New LOD**. Fetch any feature of the database first, so the mesh has a reference position.

**How it works:** Blender sends the mesh with a `PUT` request. Unlike Update, the old polygons of this LOD and their textures are dropped and the new mesh takes their place, with new polygon ids. Other LODs and addresses stay. Surfaces (walls, roofs, ...) also stay, unless you tagged faces or this LOD was stored only on its surfaces; then the old surfaces of this LOD are removed, and new ones are made from the tags.

<!-- TODO: REPLACE image / gif -->

### Delete Feature
Select a fetched feature, or type its id in the Feature field, and click **Delete Feature**. The feature and its parts are deleted permanently.

**How it works:** after you confirm, Blender sends a `DELETE` request and the API calls 3DCityDB's own delete function. It removes the feature with its geometry, attributes, textures and parts (e.g. its wall and roof surfaces). Features that are only associated with it are kept. Its objects also disappear from the Blender scene.

<!-- TODO: DELETE image / gif -->

### Attributes and change log
- **Feature Identity** and **Feature Properties** show the attributes of the fetched feature; edits are sent with the next Update or Replace.
- **Metadata** shows the change log of the feature; **Download Log** saves it as a file.

