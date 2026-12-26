import { type ReactNode, useEffect, useState } from 'react'

const WIDTH = 1920
const HEIGHT = 1080

export function stageScale(width: number, height: number): number {
  return Math.min(width / WIDTH, height / HEIGHT)
}

/** Feste 1920×1080-Komposition, die nur als Ganzes skaliert wird. */
export function StreamStage({ children }: { children: (scale: number) => ReactNode }) {
  const [scale, setScale] = useState(() => stageScale(window.innerWidth, window.innerHeight))
  useEffect(() => {
    const update = () => {
      setScale(stageScale(window.innerWidth, window.innerHeight))
    }
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('resize', update)
    }
  }, [])
  return (
    <div className="stage-frame">
      <div className="stage" style={{ transform: `translate(-50%, -50%) scale(${String(scale)})` }}>
        {children(scale)}
      </div>
    </div>
  )
}
