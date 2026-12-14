# Putting CyberPulse online with AWS (plan only)

**Status: not deployed.** This is a step-by-step plan for running CyberPulse on one
small AWS server, in your own AWS account. Nothing here has been run on AWS yet.

## What we use, and why

| Part | What it is | Why |
|---|---|---|
| **EC2 `t3.micro`** in Sydney (`ap-southeast-2`) | One small Linux server (2 CPUs, 1 GB memory) | Listed as free tier eligible. It runs our `docker-compose.yml` exactly as on a laptop. |
| **EBS disk, 20 GB gp3** | The server's hard drive | Holds the Docker volume with the SQLite database, so news survives restarts. |
| **Security group** | The server's firewall | Lets everyone see the app on port 8000, and lets only your own IP address log in with SSH. |
| **AWS Budgets** | Spending alerts | Emails you if anything starts to cost money. |

Why not other AWS services:
- **Lambda** runs code only when asked and keeps no files between runs. CyberPulse collects
  news every 5 minutes in the background and keeps it in one SQLite file, so it needs a
  server that stays on.
- **ECS, Fargate, App Runner, a load balancer or RDS** add parts and cost that one small
  server doesn't need. They would make sense with many users or several servers.

**AI summaries are off in the cloud.** The Qwen3 4B model needs about 3 GB of memory or more,
and a `t3.micro` has 1 GB. The app then shows the plain-English templates, as it does
whenever Ollama isn't running. Running the model on AWS would need a much bigger server and
would use up credits fast.

## Before you start: cost safety

1. **Sign up and choose the Free plan.** AWS says the Free plan can't create charges. It ends
   after 6 months or when the credits run out (US$100 at sign-up, up to US$200 in total),
   whichever comes first. After that the account is paused until you upgrade, and AWS deletes
   it after 90 days if you don't. Only upgrade to the Paid plan if you decide to.
2. **Turn on MFA** (a phone app code) for the root user.
3. **Create a zero-spend budget**: Billing and Cost Management, then Budgets, then Create
   budget, then the "Zero spend budget" template. It emails you when spending goes over 1 cent.
4. **Pick Sydney (`ap-southeast-2`)** in the region menu, top right, and check it each time.
   Things you create in another region keep running there unseen.

You never need AWS access keys for this plan. Everything is done in the AWS website and
over SSH. Never put a key, a password or the `.pem` file in the repo.

## Steps

### 1. Launch the server
EC2, then Launch instance:
- **Name:** `cyberpulse`
- **Image:** Ubuntu Server 24.04 LTS
- **Instance type:** `t3.micro` (check it says "Free tier eligible")
- **Key pair:** create a new one called `cyberpulse`. Your browser downloads `cyberpulse.pem`.
  Keep it private.
- **Network settings:** allow SSH from **My IP** only. Then Edit, and add a rule for
  **Custom TCP, port 8000, from anywhere** (0.0.0.0/0).
- **Storage:** 20 GB, gp3.

Launch it, then copy its **Public IPv4 address** from the instance page.

### 2. Log in
In PowerShell, in the folder with the key:
```powershell
ssh -i cyberpulse.pem ubuntu@YOUR-PUBLIC-IP
```

### 3. Add 2 GB of swap
Building the web app can need more than 1 GB of memory. Swap lets the server borrow disk space.
```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 4. Install Docker and Git
```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git
sudo usermod -aG docker ubuntu
exit
```
Log in again (step 2), so the new Docker permission applies.

### 5. Start CyberPulse
```bash
git clone https://github.com/ansh2852/cyberpulse.git
cd cyberpulse
AI_SUMMARIES=off docker compose up -d --build
```
The first build takes a few minutes. Then open `http://YOUR-PUBLIC-IP:8000`. The first news
appears after about a minute. `docker compose logs -f` shows what it's doing.

### 6. Update it later
```bash
cd cyberpulse && git pull && AI_SUMMARIES=off docker compose up -d --build
```

## Cost risks

- **Credits get used.** The server, its disk and its public IPv4 address all count. A public
  IPv4 address is US$0.005 an hour, about US$3.60 a month. Check the Sydney prices on the EC2
  pricing page before you launch, and look at Billing, then Credits, once a week.
- **Stopped isn't free.** A stopped server still pays for its disk. Terminate it to stop everything.
- **The address changes.** After a stop and start, the server gets a new public IP. An Elastic
  IP keeps it fixed, but costs money while it isn't attached, so this plan doesn't use one.
- **Bigger is costlier.** A larger instance, or running Ollama on AWS, uses credits much faster.
- **Another region.** Anything left running in another region keeps costing.

Security, for a demo: the app is read-only public news with no logins, served over plain
`http`. SSH is open only to your IP. Run `sudo apt-get update && sudo apt-get upgrade -y` now
and then.

## Shut it all down

1. EC2, Instances: select `cyberpulse`, then Instance state, then **Terminate**.
2. EC2, Volumes: delete any volume still listed as "available".
3. EC2, Elastic IPs: check there are none.
4. EC2, Key pairs and Security groups: delete the `cyberpulse` ones.
5. Billing, Bills: check nothing is still running. Check Cost Explorer again the next day.

## Not covered yet

A domain name and `https`, backups of the SQLite file, deploying automatically from GitHub,
and uptime monitoring.
