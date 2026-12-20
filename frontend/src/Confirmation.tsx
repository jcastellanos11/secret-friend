import { useId, useRef, useState, type ComponentProps } from "react";
import i18next from "i18next";
import { Dialog } from "./Dialog";
import { LoadingButton, useSlowRequest } from "./Spinner";

type Confirmation = {
  label: string;
  consequence: string;
  tone?: "warning" | "danger";
  execute: () => void | Promise<void>;
};

function ConfirmationDialog({label, consequence, tone = "warning", execute, close}: Confirmation & {close: () => void}) {
  const cancelButton = useRef<HTMLButtonElement>(null);
  const inFlight = useRef(false);
  const [pending, setPending] = useState(false);
  const description = useId();
  const slow = useSlowRequest(pending);

  async function confirm() {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    try {
      await execute();
    } finally {
      close();
    }
  }

  return <Dialog title={label} close={close} className={`action-confirmation confirm-${tone}`}
    describedBy={description} focusOnOpen={cancelButton} busy={pending}>
    <p id={description}>{consequence}</p>
    <div className="confirmation-buttons">
      <button type="button" ref={cancelButton} disabled={pending} onClick={close}>{i18next.t("cancelAction")}</button>
      <LoadingButton type="button" className="confirmation-accept" pending={pending}
        onClick={() => void confirm()}>{label}</LoadingButton>
    </div>
    {pending && <small role="status" className={slow ? undefined : "sr-only"}>
      {i18next.t(slow ? "loadingSlow" : "loading")}
    </small>}
  </Dialog>;
}

export function useConfirmation() {
  const [confirmation, ask] = useState<Confirmation>();
  return {
    ask,
    dialog: confirmation && <ConfirmationDialog {...confirmation} close={() => ask(undefined)} />,
  };
}

export function ConfirmButton({label, consequence, tone, execute, ...props}: Confirmation &
  Omit<ComponentProps<"button">, "onClick" | "children">) {
  const {ask, dialog} = useConfirmation();
  return <>
    <button {...props} type="button" aria-haspopup="dialog"
      onClick={() => ask({label, consequence, tone, execute})}>{label}</button>
    {dialog}
  </>;
}
