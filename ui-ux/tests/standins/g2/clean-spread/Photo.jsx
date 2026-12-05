// The size comes in with the props, from the shop's picture list.
export function Photo(props) {
  return <img {...props} alt={props.alt} />;
}

export function Logo() {
  return <img src="/logo.svg" width={120} height={32} alt="Sample shop" />;
}
