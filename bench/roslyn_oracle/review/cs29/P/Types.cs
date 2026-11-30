namespace Lib
{
    public class Order
    {
        public const int Max = 1;
        public static Order Make() => null;
        public class Line { public static int N; }
    }
    public class Box<T>
    {
        public static Box<T> Make() => null;
        public class Inner { }
    }
    public enum Kind { A, B }
    public class Base { public class Nested { public static int Z; } }
    public class Derived : Base { }
    namespace Sub { public class Deep { public static int Count; } }
}
public class Top
{
    public static Top Make() => null;
    public class In { public static int V; }
}
namespace System.Text.Mine { public class Enc { public static int X; } }
namespace Shop
{
    public class Lib
    {
        public class Order { public const int Max = 1; public static Order Make() => null; public class Line { public static int N; } }
        public class Box<T> { public static Box<T> Make() => null; public class Inner { } }
        public enum Kind { A, B }
        public class Base { public class Nested { public static int Z; } }
        public class Derived : Base { }
        public class Sub { public class Deep { public static int Count; } }
    }
    public class Top { public static Top Make() => null; public class In { public static int V; } }
    public class N { public class Sub { public class Deep { public static int Count; } } }
    public class GN { public class Deep { public static int Count; } }
    public class T { public class In { public static int V; } public static T Make() => null; }
}
