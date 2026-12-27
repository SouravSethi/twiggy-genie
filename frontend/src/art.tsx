import React from "react";
// Original flat-vector artwork for the Genie kitchen.
export function Bowl() {
  return (
    <svg viewBox="0 0 360 244" aria-hidden="true" className="bowl">
      <ellipse
        cx="179"
        cy="214"
        rx="126"
        ry="12"
        fill="#411328"
        opacity=".23"
      />
      <g
        stroke="#321934"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M154 122L300 16M178 130L328 42" strokeWidth="11" />
        <path
          d="M154 122L300 16M178 130L328 42"
          stroke="#ffb852"
          strokeWidth="5"
        />
        <path
          d="M61 123Q32 82 64 80Q48 40 87 55Q96 25 124 58L157 114"
          fill="#8ec965"
        />
        <path d="M61 65L120 113M81 67L81 83" fill="none" />
        <path
          d="M57 132Q60 91 97 97Q114 43 163 64Q190 28 225 74Q261 55 276 112L279 132"
          fill="#ffd454"
        />
        {[0, 1, 2].map((i) => (
          <path
            key={i}
            d={`M${96 + i * 14} 117 q0 -44 36 -39 t38 30 q18 20 36 -5`}
            fill="none"
            stroke="#9f461d"
            strokeWidth="3"
          />
        ))}
        <path
          d="M208 100Q207 69 240 61Q277 53 286 84Q315 114 266 135L211 133Z"
          fill="#fff7dc"
        />
        <circle cx="253" cy="97" r="20" fill="#ff8b21" />
        <path
          d="M43 117H304Q289 189 217 202V214H130V202Q62 184 43 117Z"
          fill="#fff9e9"
        />
        <path
          d="M52 139H294M79 173Q128 210 202 199"
          fill="none"
          stroke="#eb5140"
        />
        <path
          d="M43 115H304Q318 125 304 132H43Q29 123 43 115Z"
          fill="#fe9966"
        />
        <path
          d="M147 155v7M199 155v7M164 168q9 12 19 0"
          fill="none"
          strokeWidth="6"
        />
        <path
          d="M136 43q-13 -10 0 -21M169 40q-12 -11 0 -26"
          fill="none"
          stroke="#fff6cd"
        />
      </g>
      <g fill="#fff2a3">
        {[
          [23, 66],
          [322, 162],
          [104, 20],
          [35, 180],
        ].map(([x, y]) => (
          <path
            key={x}
            transform={`translate(${x} ${y})`}
            d="M0 -14Q2 0 13 0Q2 2 0 14Q-2 2 -13 0Q-2 -2 0 -14"
          />
        ))}
      </g>
    </svg>
  );
}
