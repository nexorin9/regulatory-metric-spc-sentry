/**
 * CLI unit tests
 * Tests the TypeScript CLI argument parsing, subprocess calling, and output formatting.
 */

import { spawn } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';

const CLI_PATH = path.resolve(__dirname, '..', 'dist', 'cli', 'index.js');

function runCli(args: string[]): Promise<{ stdout: string; stderr: string; code: number }> {
  return new Promise((resolve) => {
    const proc = spawn('node', [CLI_PATH, ...args], {
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    proc.stdout?.on('data', (data: Buffer) => {
      stdout += data.toString();
    });

    proc.stderr?.on('data', (data: Buffer) => {
      stderr += data.toString();
    });

    proc.on('close', (code) => {
      resolve({ stdout, stderr, code: code ?? 0 });
    });

    proc.on('error', (err) => {
      resolve({ stdout: '', stderr: err.message, code: 1 });
    });

    // Timeout after 90s
    setTimeout(() => {
      proc.kill();
      resolve({ stdout, stderr: 'TIMEOUT', code: 124 });
    }, 90000);
  });
}

describe('TypeScript CLI', () => {
  describe('--help', () => {
    it('should display help information', async () => {
      const result = await runCli(['--help']);
      expect(result.code).toBe(0);
      expect(result.stdout).toContain('spc-sentry');
      expect(result.stdout).toContain('--data');
      expect(result.stdout).toContain('--format');
      expect(result.stdout).toContain('--output');
    });

    it('should display help with -h', async () => {
      const result = await runCli(['-h']);
      expect(result.code).toBe(0);
      expect(result.stdout).toContain('spc-sentry');
    });
  });

  describe('--version', () => {
    it('should display version', async () => {
      const result = await runCli(['--version']);
      expect(result.code).toBe(0);
      expect(result.stdout.trim()).toBe('1.0.0');
    });

    it('should display version with -V', async () => {
      const result = await runCli(['-V']);
      expect(result.code).toBe(0);
      expect(result.stdout.trim()).toBe('1.0.0');
    });
  });

  describe('format=json', () => {
    it('should output valid JSON to stdout', async () => {
      const result = await runCli([
        '--data', 'data/samples/cesarean_section_rate.csv',
        '--format', 'json',
        '--no-color',
      ]);
      expect(result.code).toBe(0);
      // stdout should start with { (JSON object)
      expect(result.stdout.trim()).toMatch(/^\{/);
      // Should be valid JSON
      expect(() => JSON.parse(result.stdout)).not.toThrow();
    });

    it('should write JSON to file when --output is specified', async () => {
      const tmpFile = '/tmp/cli_json_test.json';
      const result = await runCli([
        '--data', 'data/samples/cesarean_section_rate.csv',
        '--format', 'json',
        '--output', tmpFile,
        '--no-color',
      ]);
      expect(result.code).toBe(0);
      expect(fs.existsSync(tmpFile)).toBe(true);
      expect(() => JSON.parse(fs.readFileSync(tmpFile, 'utf-8'))).not.toThrow();
      // Cleanup
      fs.unlinkSync(tmpFile);
    });
  });

  describe('format=html', () => {
    it('should generate HTML report with --output', async () => {
      const tmpFile = '/tmp/cli_html_test.html';
      const result = await runCli([
        '--data', 'data/samples/',
        '--format', 'html',
        '--output', tmpFile,
      ]);
      expect(result.code).toBe(0);
      // Cleanup - file may not exist if browser opened it
      if (fs.existsSync(tmpFile)) {
        fs.unlinkSync(tmpFile);
      }
    });
  });

  describe('format=cli', () => {
    it('should output CLI summary', async () => {
      const result = await runCli([
        '--data', 'data/samples/cesarean_section_rate.csv',
        '--format', 'cli',
        '--no-color',
      ]);
      expect(result.code).toBe(0);
      // Should contain SPC analysis output
      expect(result.stdout).toMatch(/SPC|告警|alert/i);
    });

    it('should support --verbose flag', async () => {
      const result = await runCli([
        '--data', 'data/samples/cesarean_section_rate.csv',
        '--format', 'cli',
        '--verbose',
        '--no-color',
      ]);
      expect(result.code).toBe(0);
    });
  });

  describe('error handling', () => {
    it('should handle missing data file gracefully', async () => {
      const result = await runCli([
        '--data', 'nonexistent_file.csv',
        '--format', 'json',
        '--no-color',
      ]);
      // Should exit with error code
      expect(result.code).not.toBe(0);
    });

    it('should report error when Python is not found', async () => {
      const result = await runCli([
        '--data', 'data/samples/',
        '--format', 'json',
        '--python-path', 'nonexistent_python_path',
      ]);
      expect(result.code).not.toBe(0);
    });
  });

  describe('timeout handling', () => {
    it('should accept --timeout parameter', async () => {
      const result = await runCli([
        '--help',
        '--timeout', '120',
      ]);
      expect(result.code).toBe(0);
    });
  });
});
