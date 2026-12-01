export default function BotonWhatsApp({ familia }) {
  const caminosTexto = Array.isArray(familia?.caminos)
    ? familia.caminos.map((item, idx) => `${idx + 1}. ${item}`).join("\n")
    : "";

  const mensaje = [
    familia?.titulo || "Resumen orientativo de TuRumbo",
    familia?.por_que || "",
    caminosTexto ? `\nOpciones:\n${caminosTexto}` : "",
    `\n${familia?.cierre || "Esta herramienta orienta, no decide."}`,
  ]
    .filter(Boolean)
    .join("\n");

  const href = `https://wa.me/?text=${encodeURIComponent(mensaje)}`;

  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="btn btn-whatsapp"
    >
      Compartir por WhatsApp
    </a>
  );
}