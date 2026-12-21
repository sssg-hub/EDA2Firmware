import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import type { Context } from '@deepseek-ai/cordis'
import { defineTool } from '@deepseek-ai/dsh-tools'

const execFileAsync = promisify(execFile)

export const name = 'embedded-ai-assistant'
export const inject = ['tools']

function projectRoot(): string {
  return process.env.EMBEDDED_AI_ASSISTANT_ROOT || process.cwd()
}

export function apply(ctx: Context) {
  ctx.tools.register(defineTool({
    name: 'embedded_validate_ir',
    description: 'Validate an embedded board IR JSON file and report deterministic errors.',
    parameters: {
      path: { type: 'string', required: true, description: 'Board IR JSON path relative to the project root or an absolute path.' },
    },
    output: {
      schema: {
        type: 'object',
        properties: {
          ok: { type: 'boolean' },
          path: { type: 'string' },
          errors: { type: 'array', items: { type: 'string' } },
        },
        required: ['ok', 'path', 'errors'],
        additionalProperties: false,
      },
      render: (_args, value) => [{
        type: 'text',
        text: value.ok
          ? `Board IR 校验通过：${value.path}`
          : `Board IR 校验失败：${value.path}\n${(value.errors ?? []).map((item) => `- ${item}`).join('\n')}`,
      }],
    },
    async execute(args, exec) {
      const root = projectRoot()
      const bridge = `${root}/tools/agent_bridge.py`
      const result = await execFileAsync('python', [bridge, 'validate-ir', args.path], {
        cwd: root,
        encoding: 'utf8',
        signal: exec.signal,
      })
      return JSON.parse(result.stdout) as {
        ok: boolean
        path: string
        errors: string[]
      }
    },
  }))
}

