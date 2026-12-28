# Optional OpenRouter planning on your computer

AetherForge can call a hosted model through OpenRouter to write the three task descriptions for a repair objective. The application still owns task IDs, capabilities, dependencies, tools, and human approval. The controlled repair generator and fixed reviewer remain separate. The LoRA training experiment is not served by this setting.

## Configure

1. Create an OpenRouter API key at [OpenRouter Keys](https://openrouter.ai/settings/keys). Set a spending limit you are comfortable with. A free model can be used subject to availability and rate limits.
2. In the [model catalog](https://openrouter.ai/models), choose a model that supports **structured outputs** (`response_format`/JSON schema). Copy its exact model ID. Check its price and data policy before using it.
3. Put these values in the existing, Git-ignored local `.env` file. Never paste the key into a tracked file, screenshot, or chat:

   ```dotenv
   AETHERFORGE_PLANNER_PROVIDER=openrouter
   AETHERFORGE_PLANNER_MODEL=your-chosen-model-id
   OPENROUTER_API_KEY=your-private-key
   AETHERFORGE_REVIEWER_PROVIDER=fixed
   ```

4. Keep the local PostgreSQL settings in `.env`, start the database and API, then start the worker as described in [Deployment](DEPLOYMENT.md). The model call occurs in the **worker**, not when the dashboard loads. Restart the worker after changing `.env`.

The planner sends the objective text to OpenRouter and the selected model provider. Do not put credentials or private repository content in an objective. The request contains no repository source, diff, test output, or tools. If the model refuses, is rate limited, does not support JSON schema, or returns invalid data, the run fails planning rather than accepting an unvalidated plan. API access and model quality require a live test with your own key; automated tests use a fake HTTP transport and spend no credits.

OpenRouter's [structured output guide](https://openrouter.ai/docs/guides/features/structured-outputs) explains model support. Its [free model page](https://openrouter.ai/collections/free-models/) lists current free options and limits.
