import { useEffect, useState } from "react";
import accesorios from "../data/accesorios.json";

export function topAccesorios(conteo = {}, n = 3) {
  return Object.entries(accesorios)
    .map(([id, tags]) => [
      id,
      tags.reduce((suma, tag) => suma + (conteo[tag] || 0), 0),
    ])
    .filter(([, puntos]) => puntos > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([id]) => id);
}

function CapaMascota({ src, alt, className = "" }) {
  const [disponible, setDisponible] = useState(true);

  useEffect(() => {
    setDisponible(true);
  }, [src]);

  if (!src || !disponible) return null;

  return (
    <img
      src={src}
      alt={alt}
      className={className}
      onError={() => setDisponible(false)}
    />
  );
}

export default function Mascota({ conteo = {}, atuendo = null, size = 220 }) {
  const activos = topAccesorios(conteo, 3);
  // ( para el rol D ) Rutas finales de capas PNG en public/mascota/
  const srcAtuendo = atuendo ? `/mascota/atuendos/${atuendo}.png` : null;

  return (
    <div className="mascota-wrapper">
      <div
        className="mascota"
        style={{ width: `${size}px`, height: `${size}px` }}
        aria-label={
          atuendo
            ? `Mascota con atuendo ${atuendo}`
            : "Mascota interactiva de orientación"
        }
      >
        <div className="mascota-placeholder" aria-hidden="true">
          <span>{atuendo || activos[0] || "base"}</span>
        </div>

        <CapaMascota
          src="/mascota/base.png"
          alt="Mascota base"
          className="capa-base"
        />

        {!atuendo &&
          activos.map((id) => (
            <CapaMascota
              key={id}
              src={`/mascota/accesorios/${id}.png`}
              alt={`Accesorio ${id}`}
              className="capa-accesorio"
            />
          ))}

        {srcAtuendo && (
          <CapaMascota
            src={srcAtuendo}
            alt={`Atuendo ${atuendo}`}
            className="capa-atuendo"
          />
        )}
      </div>

      {!atuendo && activos.length > 0 && (
        <div className="mascota-badges">
          {activos.map((acc) => (
            <span key={acc} className="badge-accesorio">
              {acc}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}