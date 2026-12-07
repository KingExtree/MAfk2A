import type { FullConfig } from '@nekosu/maa-tools'

const config: FullConfig = {
  cwd: import.meta.dirname,
  maaVersion: 'latest',
  interfacePath: 'assets/interface.json',
  check: {
    override: {
      // MPE 编辑器会把 $__mpe_config_campaign 这类元数据节点写进 pipeline，
      // 它们不参与运行；忽略其告警（否则 check 会因 warning 判失败）
      // MPE editor metadata nodes are not executed; ignore their warnings
      'mpe-config': 'ignore',
      // 重试链在 next 与 on_error 里刻意重复同一锚点：
      // 点击生效但转场超过 timeout 时，on_error 再给一轮锚点窗口，
      // 避免「重试节点认不出按钮 → error handling loop detected」直接失败。
      // 这些接线由 tools/audit_retries.py 与 tools/compare_families.py 校验。
      // Retry chains intentionally repeat anchors in next and on_error;
      // verified by tools/audit_retries.py and tools/compare_families.py
      'duplicate-next': 'ignore'
    }
  }
}

export default config
