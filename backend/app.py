from main import app


if __name__ == "__main__":
    from importlib import import_module

    uvicorn = import_module("uvicorn")
    uvicorn.run("main:app", host="0.0.0.0", port=5000, reload=True)
