import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const environmentPython = process.platform === "win32"
  ? path.join(root, "backend", ".venv", "Scripts", "python.exe")
  : path.join(root, "backend", ".venv", "bin", "python");
const hasEnvironment = existsSync(environmentPython);
const executable = hasEnvironment ? environmentPython : process.platform === "win32" ? "py" : "python3";
const args = hasEnvironment
  ? ["-m", "pytest", "tests"]
  : process.platform === "win32" ? ["-3.12", "-m", "pytest", "tests"] : ["-m", "pytest", "tests"];
const pythonResult = spawnSync(executable, args, { cwd: root, encoding: "utf8" });

if (pythonResult.error) {
  console.error(`Could not start Python tests: ${pythonResult.error.message}`);
}
process.stdout.write(pythonResult.stdout || "");
process.stderr.write(pythonResult.stderr || "");

const frontendTests = spawnSync(process.execPath, ["--test", "tests/api-proxy.test.js"], {
  cwd: path.join(root, "frontend"),
  encoding: "utf8",
});
if (frontendTests.error) {
  console.error(`Could not start frontend tests: ${frontendTests.error.message}`);
}
process.stdout.write(frontendTests.stdout || "");
process.stderr.write(frontendTests.stderr || "");

const pythonOutput = pythonResult.stdout || "";
const pythonPassed = Number(pythonOutput.match(/(\d+) passed(?:\s|,|$)/)?.[1] || 0);
const pythonFailed = Number(pythonOutput.match(/(\d+) failed(?:\s|,|$)/)?.[1] || 0);
const pythonSkipped = Number(pythonOutput.match(/(\d+) skipped(?:\s|,|$)/)?.[1] || 0);
const frontendOutput = frontendTests.stdout || "";
const frontendPassed = Number(frontendOutput.match(/# pass (\d+)/)?.[1] || 0);
const frontendFailed = Number(frontendOutput.match(/# fail (\d+)/)?.[1] || 0);
const frontendSkipped = Number(frontendOutput.match(/# skipped (\d+)/)?.[1] || 0);
const passed = pythonPassed + frontendPassed;
const failed = pythonFailed + frontendFailed;
const total = passed + failed + pythonSkipped + frontendSkipped;
if (total > 0) console.log(`Tests: ${passed} passed, ${total} total`);
process.exit(pythonResult.status === 0 && frontendTests.status === 0 ? 0 : 1);
