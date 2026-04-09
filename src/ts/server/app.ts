import express, { Express, Request, Response } from 'express';
import path from 'path';
import fs from 'fs';
import { spawn } from 'child_process';
import fileUpload from 'express-fileupload';
import { WebSocketServer, WebSocket } from 'ws';
import { randomUUID } from 'crypto';

// Initialize Express app
const app: Express = express();

// Middleware
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use(fileUpload({
  limits: { fileSize: 50 * 1024 * 1024 }, // 50MB limit
  abortOnLimit: true,
}));

// Job tracking for WebSocket push
interface Job {
  id: string;
  status: 'pending' | 'running' | 'completed' | 'error';
  result?: unknown;
  error?: string;
  clients: Set<WebSocket>;
}

const jobs = new Map<string, Job>();

// WebSocket server will be attached to HTTP server
let wss: WebSocketServer;

// Static files - serve public directory (up 2 levels from dist/server/ to project root)
const publicDir = path.join(__dirname, '..', '..', 'public');
app.use(express.static(publicDir));

// Health check endpoint
app.get('/health', (_req: Request, res: Response) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// GET /api/metrics - return list of available metric files in data/samples/
app.get('/api/metrics', (_req: Request, res: Response) => {
  try {
    const dataDir = path.join(__dirname, '..', '..', 'data', 'samples');
    if (!fs.existsSync(dataDir)) {
      res.json({ metrics: [] });
      return;
    }
    const files = fs.readdirSync(dataDir).filter(f => f.endsWith('.csv'));
    const metrics = files.map(f => ({
      filename: f,
      metric_name: f.replace('.csv', '').replace(/_/g, ' ')
    }));
    res.json({ metrics });
  } catch (error) {
    res.status(500).json({ error: 'Failed to read metrics directory' });
  }
});

// POST /api/analyze - upload CSV/Excel file and run SPC analysis
// Returns job_id immediately, pushes result via WebSocket when complete
app.post('/api/analyze', async (req: Request, res: Response) => {
  const tempDir = path.join(__dirname, '..', '..', 'temp');

  // Ensure temp directory exists
  if (!fs.existsSync(tempDir)) {
    fs.mkdirSync(tempDir, { recursive: true });
  }

  try {
    // Check if file was uploaded
    if (!req.files || !req.files.file) {
      res.status(400).json({ error: 'No file uploaded. Please upload a CSV or Excel file.' });
      return;
    }

    // Handle both single file and array of files
    const rawFile = req.files.file;
    const file = Array.isArray(rawFile) ? rawFile[0] : rawFile;

    // Validate file extension
    const filename = file.name;
    const ext = path.extname(filename).toLowerCase();
    if (ext !== '.csv' && ext !== '.xlsx' && ext !== '.xls') {
      res.status(400).json({ error: 'Invalid file format. Please upload a CSV or Excel file (.csv, .xlsx, .xls).' });
      return;
    }

    // Save uploaded file to temp directory
    const timestamp = Date.now();
    const safeFilename = `upload_${timestamp}${ext}`;
    const tempFilePath = path.join(tempDir, safeFilename);

    // Handle buffer upload (express-fileupload)
    if (file.data) {
      fs.writeFileSync(tempFilePath, file.data);
    } else {
      res.status(500).json({ error: 'Failed to process uploaded file.' });
      return;
    }

    // Parse optional query params for SPC config
    const lambda = parseFloat(req.query.lambda as string) || 0.3;
    const k = parseFloat(req.query.k as string) || 3.0;
    const windowSize = parseInt(req.query.window as string, 10) || 20;

    // Clamp lambda to valid range
    const clampedLambda = Math.max(0.1, Math.min(0.5, lambda));

    // Create job for WebSocket push
    const jobId = randomUUID();
    const job: Job = {
      id: jobId,
      status: 'pending',
      clients: new Set()
    };
    jobs.set(jobId, job);

    // Return job_id immediately
    res.json({ job_id: jobId, status: 'pending' });

    // Run analysis asynchronously and push result via WebSocket
    runPythonAnalysis(tempFilePath, clampedLambda, k, windowSize)
      .then((pythonResult) => {
        job.status = 'completed';
        job.result = pythonResult;
        // Notify all WebSocket clients subscribed to this job
        notifyJobComplete(job);
      })
      .catch((error) => {
        job.status = 'error';
        job.error = error.message;
        notifyJobComplete(job);
      })
      .finally(() => {
        // Clean up temp file
        try {
          fs.unlinkSync(tempFilePath);
        } catch {
          // Ignore cleanup errors
        }
        // Clean up job after some time
        setTimeout(() => jobs.delete(jobId), 60000);
      });
  } catch (error) {
    // Clean up temp file on error
    try {
      const files = fs.readdirSync(tempDir);
      for (const f of files) {
        if (f.startsWith('upload_')) {
          fs.unlinkSync(path.join(tempDir, f));
        }
      }
    } catch {
      // Ignore cleanup errors
    }

    const message = error instanceof Error ? error.message : 'Unknown error';
    res.status(500).json({ error: `Analysis failed: ${message}` });
  }
});

// Notify WebSocket clients about job completion
function notifyJobComplete(job: Job) {
  const message = JSON.stringify({
    job_id: job.id,
    status: job.status,
    result: job.result,
    error: job.error
  });
  job.clients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN) {
      client.send(message);
    }
  });
}

// WebSocket endpoint: GET /ws?job_id=xxx
app.get('/ws', (req: Request, res: Response) => {
  // This endpoint upgrades HTTP to WebSocket
  res.status(405).json({ error: 'Use WebSocket protocol to connect to /ws' });
});

// Helper function to run Python analysis
function runPythonAnalysis(
  filePath: string,
  lambda: number,
  k: number,
  windowSize: number,
  timeoutMs = 120000
): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const args = [
      '-m', 'src.python.main',
      '--data', filePath,
      '--format', 'json',
      '--lambda', lambda.toString(),
      '--k', k.toString(),
      '--window', windowSize.toString()
    ];

    let killed = false;
    const timer = setTimeout(() => {
      killed = true;
      proc.kill('SIGTERM');
      reject(new Error('Analysis timeout (120s). Please try with a smaller dataset.'));
    }, timeoutMs);

    const proc = spawn('python', args, {
      stdio: ['ignore', 'pipe', 'pipe'],
      cwd: path.join(__dirname, '..', '..'),
    });

    let stdout = '';
    let stderr = '';

    proc.stdout?.on('data', (data: Buffer) => {
      stdout += data.toString();
    });

    proc.stderr?.on('data', (data: Buffer) => {
      stderr += data.toString();
    });

    proc.on('error', (err) => {
      clearTimeout(timer);
      if (killed) return;
      reject(new Error(`Python process error: ${err.message}`));
    });

    proc.on('close', (code) => {
      if (killed) return;
      clearTimeout(timer);

      if (code !== 0) {
        let errorHint = stderr || 'Unknown error';
        if (stderr.includes('ModuleNotFoundError') || stderr.includes('ImportError')) {
          const match = stderr.match(/ModuleNotFoundError: No module named '(\w+)'/);
          errorHint = `Missing Python package: ${match ? match[1] : 'unknown'}. Please run: pip install -r requirements.txt`;
        } else if (stderr.includes('FileNotFoundError')) {
          errorHint = 'Data file not found. Please check the uploaded file.';
        } else if (stderr.includes('pandas')) {
          errorHint = 'Data format error. Please ensure the CSV has columns: metric_name, date, value';
        }
        reject(new Error(errorHint));
      } else {
        try {
          const result = JSON.parse(stdout);
          resolve(result);
        } catch {
          reject(new Error('Failed to parse Python output as JSON'));
        }
      }
    });
  });
}

// Start server
const PORT = process.env.PORT || 3000;
const server = app.listen(PORT, () => {
  console.log(`Server running on port ${PORT}`);
  console.log(`Health check: http://localhost:${PORT}/health`);
  console.log(`Metrics API: http://localhost:${PORT}/api/metrics`);
  console.log(`WebSocket: ws://localhost:${PORT}/ws?job_id=<job_id>`);
});

// Attach WebSocket server to HTTP server
wss = new WebSocketServer({ server });

wss.on('connection', (ws: WebSocket, req) => {
  // Parse job_id from query string
  const url = new URL(req.url || '', `http://${req.headers.host}`);
  const jobId = url.searchParams.get('job_id');

  if (!jobId) {
    ws.close(4000, 'Missing job_id parameter');
    return;
  }

  const job = jobs.get(jobId);
  if (!job) {
    ws.close(4001, 'Job not found or expired');
    return;
  }

  // Add this client to the job's client set
  job.clients.add(ws);
  console.log(`WebSocket client connected for job ${jobId}`);

  // If job is already completed or errored, send result immediately
  if (job.status === 'completed' || job.status === 'error') {
    const message = JSON.stringify({
      job_id: job.id,
      status: job.status,
      result: job.result,
      error: job.error
    });
    ws.send(message);
  }

  // Handle client disconnect
  ws.on('close', () => {
    job.clients.delete(ws);
    console.log(`WebSocket client disconnected for job ${jobId}`);
  });

  // Handle pong (heartbeat response)
  ws.on('pong', () => {
    // Client is alive
  });
});

// Heartbeat to keep connections alive (ping clients every 30s)
const heartbeatInterval = setInterval(() => {
  wss.clients.forEach((ws) => {
    if (ws.readyState === WebSocket.OPEN) {
      ws.ping();
    }
  });
}, 30000);

wss.on('close', () => {
  clearInterval(heartbeatInterval);
});

export { app, server };
