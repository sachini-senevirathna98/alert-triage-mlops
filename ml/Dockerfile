# One image for the pipeline steps and for serving, so both use the same library versions.
FROM public.ecr.aws/lambda/python:3.11
RUN pip install --no-cache-dir scikit-learn==1.4.2 numpy==1.26.4 scipy==1.13.1 pandas==2.2.3 joblib==1.4.2
COPY ml/src/ ${LAMBDA_TASK_ROOT}/
COPY config/gate.json ${LAMBDA_TASK_ROOT}/gate.json
CMD ["pipeline_handler.handler"]
