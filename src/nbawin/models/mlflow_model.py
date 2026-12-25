"""MLflow pyfunc wrapper, so a registered version loads with ``mlflow.pyfunc.load_model``."""

from pathlib import Path

import mlflow.pyfunc

from nbawin.models.model import WinModel


class WinModelPyfunc(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        self.model = WinModel.load(Path(context.artifacts["model_dir"]))

    def predict(self, context, model_input, params=None):
        return self.model.predict(model_input)
