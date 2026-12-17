#!/usr/bin/env node
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import config from './config.json' with { type: 'json' };

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dataDir = path.join(root, 'profile', 'data');
const token = process.env.GITHUB_TOKEN;

if (!token) {
  console.log('GITHUB_TOKEN is not set; leaving profile/data untouched.');
  process.exit(0);
}

const end = new Date();
const start = new Date(end.getTime() - 370 * 24 * 60 * 60 * 1000);
const iso = (d) => d.toISOString().replace('.000', '');
const query = `query ProfileCards {
  user(login: "${config.username}") {
    login name bio location avatarUrl createdAt
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 100) { edges { size node { name } } }
      }
    }
    contributionsCollection(from: "${iso(start)}", to: "${iso(end)}") {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
    }
  }
}`;

const response = await fetch('https://api.github.com/graphql', {
  method: 'POST',
  headers: {
    authorization: `Bearer ${token}`,
    'content-type': 'application/json',
    'user-agent': 'bulshaawi42-profile-cards'
  },
  body: JSON.stringify({ query })
});
if (!response.ok) throw new Error(`GitHub GraphQL returned ${response.status}`);
const payload = await response.json();
if (payload.errors?.length) throw new Error(payload.errors.map((e) => e.message).join('; '));
const user = payload.data?.user;
if (!user) throw new Error(`GitHub user ${config.username} was not found`);

const repositories = user.repositories.nodes;
const languages = {};
for (const repo of repositories) {
  for (const edge of repo.languages.edges) {
    const name = edge.node.name;
    languages[name] = (languages[name] || 0) + edge.size;
  }
}
const calendar = user.contributionsCollection.contributionCalendar;
const data = {
  fetchedAt: new Date().toISOString(),
  username: user.login,
  name: user.name || user.login,
  bio: user.bio || '',
  location: user.location || '',
  avatarUrl: user.avatarUrl,
  createdAt: user.createdAt,
  followers: user.followers.totalCount,
  repos: user.repositories.totalCount,
  stars: repositories.reduce((sum, repo) => sum + repo.stargazerCount, 0),
  commits: user.contributionsCollection.totalCommitContributions,
  pullRequests: user.contributionsCollection.totalPullRequestContributions,
  issues: user.contributionsCollection.totalIssueContributions,
  contributions: calendar.totalContributions,
  contributionDays: calendar.weeks.flatMap((week) => week.contributionDays),
  languages
};

await mkdir(dataDir, { recursive: true });
await writeFile(path.join(dataDir, 'github.json'), `${JSON.stringify(data, null, 2)}\n`);
const photo = await fetch(data.avatarUrl, { headers: { 'user-agent': 'bulshaawi42-profile-cards' } });
if (photo.ok) await writeFile(path.join(dataDir, 'avatar.jpg'), Buffer.from(await photo.arrayBuffer()));
console.log(`Fetched public GitHub data for ${user.login}.`);
