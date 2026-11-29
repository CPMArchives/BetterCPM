/* Focused regression: DRQ signal and status must agree on assertion/byte write. */
import java.lang.reflect.Proxy;

public class FdcDrqCheck {
    @SuppressWarnings("unchecked")
    private static <T> T stub(Class<T> type) {
        return (T)Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{type},(p,m,a)-> {
            if (m.getReturnType()==boolean.class) return false;
            if (m.getReturnType()==int.class) return 0;
            return null;
        });
    }
    public static void main(String[] args) {
        WD1793 fdc=new WD1793(0x10,stub(Interruptor.class));
        fdc.setController(stub(WD1793Controller.class));
        fdc.raiseDrq();
        boolean signal=fdc.drqRaised_m;
        int raised=fdc.in(0x10)&2;
        fdc.out(0x13,0x5a);
        int consumed=fdc.in(0x10)&2;
        System.out.println("{\"signal_raised\":"+signal+",\"raised_status\":"+raised+
                           ",\"consumed_status\":"+consumed+"}");
    }
}
