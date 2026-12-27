<!-- Just a setup guide for the AI half of the app (covers which azure services to create, which keys go in .env, etc.) -->

# Setting up Azure

The app runs without any of this. Azure adds written answers, vector and hybrid search, better reading of tables, the AI scorecard, and a place to host it.

Put everything in one resource group called `deal-risk-reader`. Then one click deletes it all.

### 1. Money first
In the portal, open **Cost Management**, then **Budgets**, and add a budget of $20 with an email alert. An alert does not stop the spending. It only tells you.

### 2. Azure OpenAI
1. Create an Azure OpenAI resource.
2. Deploy one small chat model and one embedding model. I use `gpt-4.1-mini`, named `chat`, and `text-embedding-3-small`, named `embed`. Microsoft retires `gpt-4.1-mini` on April 14, 2027, so it has to be swapped before then. Only the deployment changes, not the code. Check [the retirement dates](https://learn.microsoft.com/azure/foundry/concepts/model-lifecycle-retirement) first.
3. Copy the endpoint, one key, and the two names you gave the deployments into `.env`.
4. Copy the prices for your models from the pricing page into `PRICE_CHAT_IN`, `PRICE_CHAT_OUT` and `PRICE_EMBED`. Without them the app shows no cost, so it never shows a wrong one.

**On a student account:** only about five regions are allowed, and the list is different for everyone. Find yours in the portal under Policy, Assignments, "Allowed resource deployment regions". Newer models had a quota of zero for me. `gpt-4.1-mini` worked.

If it says "insufficient quota", try another region, then another small model, then ask for more quota.

### 3. Azure AI Search
Create it on the **Free** tier. Copy the endpoint and an admin key.

### 4. Document Intelligence
Create it on the **Free F0** tier. It reads 500 pages a month, 2 pages at a time. The risk sections of both reports are 25 pages, and every page is saved after the first time.

### 5. Check, then build

```bash
cp .env.example .env              # then fill it in
python backend/check_setup.py     # must say OK three times
python scripts/build.py --azure
python scripts/save_examples.py
LIVE=1 python -m pytest backend/tests/test_live.py
```

### 6. History in Azure SQL
Create an Azure SQL database with the **free offer**. When it asks what to do at the free limit, pick **auto-pause until next month**. Put the connection string in `AZURE_SQL_CONNECTION`. The app makes its own table.

### 7. Put it online
1. Create an App Service for Linux with Python 3.12.
2. In **Environment variables**, add everything from your `.env`, plus `DATA_DIR=/home/data` and `SCM_DO_BUILD_DURING_DEPLOYMENT=true`. Keys go here and never in the code.
3. Set the startup command:
   ```
   python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
   ```
4. Upload the data once. It is not in the repo:
   ```bash
   (cd data && zip -r ../data.zip out reports)
   az webapp deploy -g deal-risk-reader -n YOUR_APP --src-path data.zip --type zip --target-path /home/data --restart true
   rm data.zip
   ```
5. Let GitHub sign in without a password: follow [this Microsoft guide](https://learn.microsoft.com/azure/app-service/deploy-github-actions). Then add `AZURE_WEBAPP_NAME`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID` as repository **variables**.

From then on, every push to main runs the tests, and deploys only if they pass.

### If a key ever ends up on GitHub
Make a new key in the portal right away. Deleting the file does not remove it from the history.
