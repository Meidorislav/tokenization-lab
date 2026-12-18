import katex from 'katex'
import 'katex/dist/katex.min.css'
export default function Formula({ tex }: { tex: string }) {
  // Expressions come from fixed templates with numeric substitutions only.
  return (
    <div
      className="formula"
      dangerouslySetInnerHTML={{
        __html: katex.renderToString(tex, { displayMode: true, trust: false, throwOnError: false }),
      }}
    />
  )
}
