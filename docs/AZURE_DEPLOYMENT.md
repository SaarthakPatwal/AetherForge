# Host AetherForge on Azure

This puts the website and the agents on Azure Container Apps, with a free Neon database and Groq as the model.

> **Status:** live since 2026-12-30 at [this address](https://aetherforge.wonderfulsea-4cfddd08.indonesiacentral.azurecontainerapps.io/dashboard/). A question about a public repository was answered there by seven agents in about a minute. Automatic deployment ran successfully the same day.

```mermaid
flowchart LR
  Push[Push to main] --> Checks[GitHub Actions: tests]
  Checks --> Image[Container image on ghcr.io]
  Image --> Site[Website]
  Person --> Site
  Site -- starts --> Worker[Worker job]
  Site --> Neon[(Neon PostgreSQL)]
  Worker --> Neon
  Worker --> Groq
```

The website sleeps when nobody uses it, so the first visit after a pause is slow. The worker runs only while there is work.

## What you need

- An [Azure for Students](https://azure.microsoft.com/en-us/free/students) subscription. It asks for a college email and [no card](https://learn.microsoft.com/en-us/azure/education-hub/about-azure-for-students).
- A free [Neon](https://neon.com) account and a free Groq API key.

Never choose "Pay as you go". Without it, Azure [turns the app off](https://azure.microsoft.com/en-us/free/students) when the student credit ends.

## 1. Publish the image

Push to `main`. After the tests pass, the workflow **Build container and deploy to Azure** publishes the image and skips the deployment.

Then open your GitHub profile > **Packages** > **aetherforge** > **Package settings** > **Change visibility** > **Public**. Azure can then download it without a password. The image holds only code that is already public.

## 2. Find a region you may use

Student subscriptions allow only a few regions. In the [Azure portal](https://portal.azure.com), search for **Policy**, open **Assignments**, then **Allowed resource deployment regions**, and note the list. Container Apps is not offered everywhere: India South Central refused it on 2026-12-30, while Indonesia Central accepted it.

## 3. Create the database

In Neon, create a project on the Free plan, in the region closest to your Azure one. Open **Connect**, turn **Connection pooling** off, and copy the connection string to a private place.

## 4. Create everything on Azure

Open **Cloud Shell** (the `>_` icon in the portal) and choose **Bash**. If it asks about storage, choose the option without a storage account.

```bash
git clone https://github.com/SaarthakPatwal/AetherForge.git && cd AetherForge
```

```bash
bash infra/azure/setup.sh YOUR_REGION
```

It asks for the connection string, the Groq key, and an invite code that you choose. Then it creates the resources, prepares the database, and prints your website address.

## 5. Turn on automatic deployment

Add the three printed values in GitHub under **Settings > Secrets and variables > Actions > Variables**. They are not secret. From then on, every push to `main` that passes the tests is deployed.

## 6. Check it

1. Open the website and create an account with your invite code.
2. Run the risk demo. It should reach "Needs your decision".
3. Ask a question about a small public repository.

## Good to know

- **Cost:** Container Apps has a [monthly free amount](https://learn.microsoft.com/en-us/azure/container-apps/billing). The website is limited to one small copy, and stored logs are off because they can cost money. Check **Cost Management** in the portal after a few days.
- **Groq:** the free plan allows about 100 requests a day, enough for roughly 7 to 11 questions across everyone. Each account may start five runs a day.
- **Your visitors' code:** only public repositories can be asked about, and their code goes to Groq.
- **Not available here:** code repair needs Docker, and search by meaning needs a local model. Both work on your computer.
- **Something failed:** open the job **aetherforge-worker** in the portal and look at **Execution history**.
- **Remove everything:** `az group delete --name aetherforge`. The database stays in Neon.
