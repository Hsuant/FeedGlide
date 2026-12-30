import json
import random
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

from circle.schema import readable_snapshot, valid_errors
from deploy.stage import render_home

PORT = 1223
ROOT = Path(__file__).resolve().parent
app = FastAPI(title='FeedGlide')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['GET'])


@app.get('/static/index.html', include_in_schema=False)
def legacy_home():
    return RedirectResponse('/')


for route, folder in [('static', 'static'), ('main', 'main'), ('fclite', 'main/fclite')]:
    app.mount('/' + route, StaticFiles(directory=ROOT / folder), name=route)


@app.get('/')
def root():
    return HTMLResponse(render_home())


@app.get('/favicon.ico')
@app.get('/bg-light.webp')
@app.get('/bg-dark.webp')
@app.get('/fclite.css')
@app.get('/fclite.js')
def resource(request: Request):
    asset = request.url.path.rsplit('/', 1)[-1]
    folder = 'main' if asset.startswith('fclite.') else 'static'
    return FileResponse(ROOT / folder / asset)


def _read_json(path, *, random_article=False):
    try:
        data = json.loads((ROOT / path).read_bytes())
    except FileNotFoundError:
        return JSONResponse({'error': 'File not found'}, status_code=404)
    except (json.JSONDecodeError, UnicodeError):
        return JSONResponse({'error': 'Failed to decode JSON'}, status_code=500)

    if path == 'all.json':
        data = readable_snapshot(data)
    elif not valid_errors(data):
        data = None
    if data is None:
        return JSONResponse({'error': 'Invalid snapshot'}, status_code=500)
    if random_article:
        if not data['article_data']:
            return JSONResponse({'error': 'No articles available'}, status_code=404)
        data = random.choice(data['article_data'])
    return JSONResponse(data)


@app.get('/all.json')
def get_all_articles():
    return _read_json('all.json')


@app.get('/errors.json')
def get_error_friends():
    return _read_json('errors.json')


@app.get('/random')
def get_random_article():
    return _read_json('all.json', random_article=True)


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=PORT)
