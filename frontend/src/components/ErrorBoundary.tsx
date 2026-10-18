import { Component, type ErrorInfo, type ReactNode } from 'react'

/**
 * 全局错误边界：任一子组件渲染异常时展示可恢复的错误页，而不是整页白屏。
 * 说明：错误边界捕获渲染期异常（事件回调里的异常仍需各自 try/catch）。
 */
export default class ErrorBoundary extends Component<
  { children: ReactNode; lang?: 'zh-CN' | 'en-US' },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // 保留到控制台，便于结合后端 X-Request-ID 排查
    console.error('[ErrorBoundary]', error, info.componentStack)
  }

  render() {
    const { error } = this.state
    const zh = (this.props.lang ?? 'zh-CN') === 'zh-CN'
    if (!error) return this.props.children
    return (
      <div className="error-boundary">
        <h2>{zh ? '页面出错了' : 'Something went wrong'}</h2>
        <p className="error-boundary-msg">{error.message}</p>
        <div className="error-boundary-actions">
          <button type="button" className="lm-btn lm-tap" onClick={() => this.setState({ error: null })}>
            {zh ? '重试' : 'Retry'}
          </button>
          <button type="button" className="lm-btn lm-tap" onClick={() => window.location.reload()}>
            {zh ? '刷新页面' : 'Reload'}
          </button>
        </div>
      </div>
    )
  }
}
