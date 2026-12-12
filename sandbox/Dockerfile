FROM python:3.11-slim
RUN pip install --no-cache-dir numpy==1.26.4 scipy==1.13.1 scikit-image==0.24.0 opencv-python-headless==4.10.0.84
WORKDIR /opt/bioimage
COPY worker.py /opt/bioimage/worker.py
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
USER 65532:65532
ENTRYPOINT ["python","-I","-B","/opt/bioimage/worker.py"]
