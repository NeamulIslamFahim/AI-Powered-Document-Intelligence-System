import { createHash } from "node:crypto";
import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const backendPath = path.join(projectRoot, "backend");
const frontendPath = path.join(projectRoot, "frontend");
const requirementsPath = path.join(backendPath, "requirements.txt");
const virtualEnvPath = path.join(backendPath, ".venv");
const pythonPath = process.platform === "win32"
  ? path.join(virtualEnvPath, "Scripts", "python.exe")
  : path.join(virtualEnvPath, "bin", "python");
const isWindows = process.platform === "win32";
const npmCommand = isWindows ? "npm.cmd" : "npm";
const children = [];
let stopping = false;

function readRootEnv() {
  const envPath = path.join(projectRoot, ".env");
  if (!existsSync(envPath)) {
    throw new Error("Root .env file is missing. Copy .env.example to .env and configure it first.");
  }

  for (const rawLine of readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const separator = line.indexOf("=");
    if (separator < 1) throw new Error("Invalid root .env line. Expected KEY=VALUE.");

    const name = line.slice(0, separator).trim();
    let value = line.slice(separator + 1).trim();
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      value = value.slice(1, -1);
    }
    process.env[name] = value;
  }
}

function run(command, args, options = {}) {
  const result = spawnSync(command, args, {
    cwd: options.cwd || projectRoot,
    env: process.env,
    stdio: "inherit",
    shell: isWindows && command === npmCommand,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${command} exited with status ${result.status}.`);
}

function replaceDatabasePasswordPlaceholder() {
  const scriptPath = path.join(path.dirname(fileURLToPath(import.meta.url)), "set_db_password.py");
  const envPath = path.join(projectRoot, ".env");
  const command = isWindows ? "py" : "python3";
  const args = isWindows
    ? ["-3.12", scriptPath, envPath]
    : [scriptPath, envPath];
  run(command, args);
}

function installDependencies() {
  if (!existsSync(pythonPath)) {
    const venvArgs = isWindows
      ? ["-3.12", "-m", "venv", virtualEnvPath]
      : ["-m", "venv", virtualEnvPath];
    run(isWindows ? "py" : "python3", venvArgs);
  }

  const requirementsHash = createHash("sha256").update(readFileSync(requirementsPath)).digest("hex");
  const markerPath = path.join(virtualEnvPath, "requirements.sha256");
  const installedHash = existsSync(markerPath) ? readFileSync(markerPath, "utf8").trim() : "";
  if (requirementsHash !== installedHash) {
    run(pythonPath, ["-m", "pip", "install", "-r", requirementsPath]);
    writeFileSync(markerPath, requirementsHash);
  }

  if (!existsSync(path.join(frontendPath, "node_modules"))) {
    run(npmCommand, ["install"], { cwd: frontendPath });
  }
}

function stopChildren() {
  if (stopping) return;
  stopping = true;
  for (const child of children) {
    if (!child.killed) child.kill();
  }
}

function startChild(name, command, args, cwd) {
  const child = spawn(command, args, {
    cwd,
    env: process.env,
    stdio: "inherit",
    shell: isWindows && command === npmCommand,
  });
  children.push(child);
  child.on("error", (error) => {
    console.error(`${name} could not start: ${error.message}`);
    stopChildren();
    process.exitCode = 1;
  });
  child.on("exit", (code, signal) => {
    if (stopping) return;
    console.error(`${name} stopped${signal ? ` (${signal})` : ` with exit code ${code}`}.`);
    stopChildren();
    process.exitCode = code || 1;
  });
}

async function waitForBackend() {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline && !stopping) {
    try {
      const response = await fetch("http://localhost:8000/health", { signal: AbortSignal.timeout(1500) });
      if (response.ok) return;
    } catch {
      // The API is still starting or applying its database migrations.
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("Backend did not become ready; the processing worker was not started.");
}

try {
  readRootEnv();
  if (!process.env.DATABASE_URL?.startsWith("postgresql")) {
    throw new Error("Set DATABASE_URL to a PostgreSQL connection string in the root .env file.");
  }
  if (/postgresql\+psycopg:\/\/[^:/@]+:CHANGE_ME@/.test(process.env.DATABASE_URL)) {
    replaceDatabasePasswordPlaceholder();
    readRootEnv();
  }

  installDependencies();
  const nextCli = path.join(frontendPath, "node_modules", "next", "dist", "bin", "next");
  startChild("Backend", pythonPath, ["-m", "uvicorn", "app.main:app", "--reload"], backendPath);
  await waitForBackend();
  startChild("Processing worker", pythonPath, ["-m", "app.worker"], backendPath);
  startChild("Frontend", process.execPath, [nextCli, "dev"], frontendPath);

  console.log("Frontend: http://localhost:3000");
  console.log("API docs: http://localhost:8000/docs");
  console.log("Press Ctrl+C to stop the services and processing worker.");
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}

process.on("SIGINT", stopChildren);
process.on("SIGTERM", stopChildren);
