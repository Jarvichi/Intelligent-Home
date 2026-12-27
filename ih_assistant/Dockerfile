ARG BUILD_FROM=python:3.12-slim
FROM ${BUILD_FROM}
# The add-on itself is stdlib only (tzdata comes with the base image; if the timezone is missing it falls back to UTC and says so).
# The packages and the model below are for the background cut-out of new profile pictures (app/cutout.py). Pinned: packages by version,
# the isnet-general-use model (about 179 MB, from the rembg release) by sha256.
# resvg-py draws Clara's character into PNG (app/character.py): one self-contained wheel, no system libraries.
RUN pip install --no-cache-dir "onnxruntime==1.32.0" "numpy==2.5.5" "pillow==13.0.0" "resvg-py==0.6.0" && python3 -c "import numpy, PIL, onnxruntime, resvg_py"
RUN mkdir -p /models \
 && python3 -c "import urllib.request; urllib.request.urlretrieve('https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx', '/models/isnet.onnx')" \
 && echo "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a  /models/isnet.onnx" | sha256sum -c -
COPY app /app
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
